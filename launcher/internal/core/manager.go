// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
)

// Config настраивает Manager. Пустые поля получают значения по умолчанию.
type Config struct {
	Root        string // каталог лаунчера
	ManifestURL string // адрес или путь к файлу
	Platform    string // linux, windows, macos
	Fetcher     Fetcher
	Runner      Runner
}

// Manager реализует Core на диске.
type Manager struct {
	cfg   Config
	store store
	mu    sync.Mutex
}

var _ Core = (*Manager)(nil)

// New создаёт ядро. Каталог создаётся при первой записи.
func New(cfg Config) (*Manager, error) {
	if cfg.Root == "" {
		root, err := DefaultRoot()
		if err != nil {
			return nil, err
		}
		cfg.Root = root
	}
	root, err := filepath.Abs(cfg.Root)
	if err != nil {
		return nil, err
	}
	cfg.Root = root
	if cfg.ManifestURL == "" {
		cfg.ManifestURL = DefaultManifestURL
	}
	if cfg.Platform == "" {
		cfg.Platform = HostPlatform()
	}
	if cfg.Fetcher == nil {
		cfg.Fetcher = NewHTTPFetcher()
	}
	if cfg.Runner == nil {
		cfg.Runner = OSRunner{}
	}
	return &Manager{cfg: cfg, store: store{root}}, nil
}

func (m *Manager) Refresh(ctx context.Context) ([]Status, error) {
	fetchErr := m.fetchManifest(ctx)
	list, err := m.List()
	if err != nil {
		return nil, errors.Join(fetchErr, err)
	}
	return list, fetchErr
}

func (m *Manager) fetchManifest(ctx context.Context) error {
	body, _, err := m.cfg.Fetcher.Fetch(ctx, m.cfg.ManifestURL)
	if err != nil {
		return fmt.Errorf("не удалось получить список версий: %w", err)
	}
	defer body.Close()
	b, err := io.ReadAll(io.LimitReader(body, 16<<20))
	if err != nil {
		return fmt.Errorf("не удалось получить список версий: %w", err)
	}
	if _, err := ParseManifest(b); err != nil {
		return err
	}
	// ASSUMPTION: https и sha256 в манифесте достаточно для V1.
	// TODO(team): подпись манифеста (minisign или sigstore). Сейчас доверие
	// держится на https и правах в репозитории.
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.store.writeAtomic(m.store.manifestPath(), b)
}

func (m *Manager) manifest() (*Manifest, error) {
	b, err := os.ReadFile(m.store.manifestPath())
	if errors.Is(err, fs.ErrNotExist) {
		return nil, ErrNoManifest
	}
	if err != nil {
		return nil, err
	}
	return ParseManifest(bytes.TrimSpace(b))
}

func (m *Manager) List() ([]Status, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	st, err := m.store.load()
	if err != nil {
		return nil, err
	}
	man, err := m.manifest()
	if errors.Is(err, ErrNoManifest) {
		man = &Manifest{}
	} else if err != nil {
		return nil, err
	}

	rows := map[string]*Status{}
	for _, v := range man.Versions {
		latest := man.Latest(v.Upstream)
		for _, mode := range []Mode{Tiles, Console} {
			key := AssetKey(m.cfg.Platform, mode)
			_, full := latest.RuFull[key]
			_, official := latest.Official[key]
			data := official && latest.RuData != nil
			if full || data {
				rows[slotKey(v.Upstream, mode)] = &Status{Upstream: v.Upstream, Mode: mode,
					HasFull: full, HasData: data, RuRevision: latest.RuRevision}
			}
		}
	}
	for key, sl := range st.Slots {
		if sl.Current == nil {
			continue
		}
		row := rows[key]
		if row == nil {
			up, mode := filepath.Split(key)
			row = &Status{Upstream: filepath.Clean(up), Mode: Mode(mode)}
			rows[key] = row
		}
		row.Installed, row.Previous = sl.Current, sl.Previous
		row.UpdateAvailable = (row.HasFull || row.HasData) &&
			(row.RuRevision > sl.Current.RuRevision || row.HasFull && sl.Current.Kind == DataOnly)
	}
	out := make([]Status, 0, len(rows))
	for _, r := range rows {
		out = append(out, *r)
	}
	sort.Slice(out, func(i, j int) bool {
		if c := CompareVersions(out[i].Upstream, out[j].Upstream); c != 0 {
			return c > 0
		}
		return out[i].Mode > out[j].Mode // tiles раньше console
	})
	return out, nil
}

func (m *Manager) Install(ctx context.Context, r InstallRequest, p Progress) (*Build, error) {
	if p == nil {
		p = func(string, int64, int64) {}
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	man, err := m.manifest()
	if err != nil {
		return nil, err
	}
	v := man.Latest(r.Upstream)
	if v == nil {
		return nil, fmt.Errorf("%w: %s", ErrUnavailable, r.Upstream)
	}
	key := AssetKey(m.cfg.Platform, r.Mode)
	pkg, full := v.RuFull[key]
	b := &Build{Kind: Full, RuRevision: v.RuRevision, ID: fmt.Sprintf("ru%d", v.RuRevision)}
	if r.DataOnly || !full {
		var ok bool
		if pkg, ok = v.Official[key]; !ok || v.RuData == nil {
			return nil, fmt.Errorf("%w: %s %s", ErrUnavailable, r.Upstream, key)
		}
		b.Kind, b.ID = DataOnly, fmt.Sprintf("data%d", v.RuRevision)
	}

	st, err := m.store.load()
	if err != nil {
		return nil, err
	}
	sl := st.Slots[slotKey(r.Upstream, r.Mode)]
	if sl == nil {
		sl = &slot{}
		st.Slots[slotKey(r.Upstream, r.Mode)] = sl
	}

	file, err := download(ctx, m.cfg.Fetcher, pkg, m.store.cacheDir(), "Загрузка игры", p)
	if err != nil {
		return nil, err
	}
	dataFile := ""
	if b.Kind == DataOnly {
		dataFile, err = download(ctx, m.cfg.Fetcher, *v.RuData, m.store.cacheDir(), "Загрузка описаний", p)
		if err != nil {
			return nil, err
		}
	}

	p("Распаковка", 0, 0)
	dir := m.store.slotDir(r.Upstream, r.Mode)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return nil, err
	}
	staging, err := os.MkdirTemp(dir, ".staging-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(staging)
	build := filepath.Join(staging, "build")
	if err := os.Mkdir(build, 0o755); err != nil {
		return nil, err
	}
	if m.cfg.Platform == "linux" && b.Kind == DataOnly {
		err = extractAppImage(ctx, file, build)
	} else {
		err = extractZip(file, build)
	}
	if err != nil {
		return nil, err
	}
	if b.Binary, err = findOne(build, binaryPatterns[m.cfg.Platform]); err != nil {
		return nil, err
	}
	if b.Kind == DataOnly {
		// TODO(team): правка файлов внутри .app может нарушить подпись macOS,
		// проверить на живой системе (docs/RISKS.md).
		if err := overlayData(dataFile, build, filepath.Join(staging, "data")); err != nil {
			return nil, err
		}
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}

	// Переустановка той же ревизии: старая копия уходит в staging и удаляется.
	final := filepath.Join(dir, b.ID)
	if _, err := os.Stat(final); err == nil {
		if err := os.Rename(final, filepath.Join(staging, "old")); err != nil {
			return nil, fmt.Errorf("копия занята, закройте игру: %w", err)
		}
	}
	if err := os.Rename(build, final); err != nil {
		return nil, err
	}
	drop := ""
	if sl.Current == nil || sl.Current.ID != b.ID {
		if sl.Previous != nil && sl.Previous.ID != b.ID {
			drop = sl.Previous.ID
		}
		sl.Previous = sl.Current
	}
	sl.Current = b
	if err := m.store.save(st); err != nil {
		return nil, err
	}
	if drop != "" {
		_ = os.RemoveAll(filepath.Join(dir, drop))
	}
	_ = sanitizeInitFonts(filepath.Join(m.store.userDir(r.Upstream), "init.txt"))
	return b, nil
}

func (m *Manager) Launch(r LaunchRequest) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	st, err := m.store.load()
	if err != nil {
		return err
	}
	sl := st.Slots[slotKey(r.Upstream, r.Mode)]
	if sl == nil || sl.Current == nil {
		return ErrNotInstalled
	}
	switch r.Lang {
	case "":
		r.Lang = "ru"
	case "ru", "en":
	default:
		return fmt.Errorf("неизвестный язык %q", r.Lang)
	}
	user := m.store.userDir(r.Upstream)
	if err := os.MkdirAll(user, 0o755); err != nil {
		return err
	}
	// ASSUMPTION: сохранения общие для всех копий одной версии upstream: формат
	// сохранений мы не меняем (проверено в обе стороны на 0.35.0 console).
	// Свой init.txt, чтобы не читать настройки официальной установки.
	rc := filepath.Join(user, "init.txt")
	if _, err := os.Stat(rc); errors.Is(err, fs.ErrNotExist) {
		text := "# Настройки DCSS для русской версии. Язык задаёт лаунчер.\n"
		if err := os.WriteFile(rc, []byte(text), 0o644); err != nil {
			return err
		}
	} else {
		_ = sanitizeInitFonts(rc)
	}
	bin := filepath.Join(m.store.slotDir(r.Upstream, r.Mode), sl.Current.ID,
		filepath.FromSlash(sl.Current.Binary))
	if _, err := os.Stat(bin); err != nil {
		return fmt.Errorf("файлы игры повреждены, установите заново: %w", err)
	}
	return m.cfg.Runner.Start(Command{
		Path: bin,
		// extra-opt-last сильнее init.txt, поэтому переключатель языка надёжен.
		Args:     []string{"-dir", user, "-rc", rc, "-extra-opt-last", "language=" + r.Lang},
		Dir:      filepath.Dir(bin),
		Terminal: r.Mode == Console,
		LogPath:  filepath.Join(user, "launch.log"),
	})
}

func (m *Manager) Rollback(upstream string, mode Mode) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	st, err := m.store.load()
	if err != nil {
		return err
	}
	sl := st.Slots[slotKey(upstream, mode)]
	if sl == nil || sl.Current == nil {
		return ErrNotInstalled
	}
	if sl.Previous == nil {
		return ErrNoPrevious
	}
	sl.Current, sl.Previous = sl.Previous, sl.Current
	return m.store.save(st)
}

func (m *Manager) Uninstall(upstream string, mode Mode, removeSaves bool) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	st, err := m.store.load()
	if err != nil {
		return err
	}
	// Ключ берётся только из нашего состояния, поэтому путь удаления не может
	// прийти снаружи.
	key := slotKey(upstream, mode)
	if sl := st.Slots[key]; sl == nil || sl.Current == nil {
		return ErrNotInstalled
	}
	if !stableRe.MatchString(upstream) {
		return fmt.Errorf("неверная версия %q", upstream)
	}
	delete(st.Slots, key)
	if err := m.store.save(st); err != nil {
		return err
	}
	if err := os.RemoveAll(m.store.slotDir(upstream, mode)); err != nil {
		return err
	}
	if removeSaves {
		return os.RemoveAll(m.store.userDir(upstream))
	}
	return nil
}

// sanitizeInitFonts убирает из init.txt временный блок «# dcss-ru fonts»
// и битые пути tile_font_*_file (например, на удалённую ревизию ru4),
// не трогая валидные пользовательские шрифты.
func sanitizeInitFonts(rcPath string) error {
	raw, err := os.ReadFile(rcPath)
	if err != nil {
		if errors.Is(err, fs.ErrNotExist) {
			return nil
		}
		return err
	}
	lines := strings.Split(string(raw), "\n")
	out := make([]string, 0, len(lines))
	inBlock := false
	changed := false
	for _, line := range lines {
		trimmed := strings.TrimSpace(line)
		if strings.HasPrefix(trimmed, "# dcss-ru fonts") {
			inBlock = true
			changed = true
			continue
		}
		if inBlock {
			if strings.HasPrefix(trimmed, "tile_font_") {
				changed = true
				continue
			}
			inBlock = false
		}
		if strings.HasPrefix(trimmed, "tile_font_") {
			if eq := strings.IndexByte(trimmed, '='); eq > 0 {
				key := strings.TrimSpace(trimmed[:eq])
				val := strings.TrimSpace(trimmed[eq+1:])
				if strings.HasSuffix(key, "_file") && val != "" {
					if filepath.IsAbs(val) {
						if _, statErr := os.Stat(val); statErr != nil {
							changed = true
							continue
						}
					}
				}
			}
		}
		out = append(out, line)
	}
	if !changed {
		return nil
	}
	return os.WriteFile(rcPath, []byte(strings.Join(out, "\n")), 0o644)
}
