// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

type recorder struct{ got []Command }

func (r *recorder) Start(c Command) error { r.got = append(r.got, c); return nil }

func makeZip(t *testing.T, files map[string]string) []byte {
	t.Helper()
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	for name, body := range files {
		h := &zip.FileHeader{Name: name, Method: zip.Deflate}
		h.SetMode(0o644)
		if strings.HasSuffix(name, "crawl") {
			h.SetMode(0o755)
		}
		if target, ok := strings.CutPrefix(body, "link:"); ok {
			h.SetMode(os.ModeSymlink | 0o777)
			body = target
		}
		w, err := z.CreateHeader(h)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := w.Write([]byte(body)); err != nil {
			t.Fatal(err)
		}
	}
	if err := z.Close(); err != nil {
		t.Fatal(err)
	}
	return buf.Bytes()
}

// server раздаёт файлы и манифест с 127.0.0.1.
type server struct {
	*httptest.Server
	files map[string][]byte
	hits  map[string]int
	man   Manifest
}

func newServer(t *testing.T) *server {
	s := &server{files: map[string][]byte{}, hits: map[string]int{}, man: Manifest{Schema: 1}}
	s.Server = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		s.hits[r.URL.Path]++
		if r.URL.Path == "/manifest.json" {
			_ = json.NewEncoder(w).Encode(s.man)
			return
		}
		b, ok := s.files[r.URL.Path]
		if !ok {
			http.NotFound(w, r)
			return
		}
		_, _ = w.Write(b)
	}))
	t.Cleanup(s.Close)
	return s
}

func (s *server) asset(path string, body []byte) Asset {
	s.files[path] = body
	sum := sha256.Sum256(body)
	return Asset{URL: s.URL + path, SHA256: hex.EncodeToString(sum[:]), Size: int64(len(body))}
}

func (s *server) release(t *testing.T, up string, rev int, full bool) *Version {
	tag := up + "-" + string(rune('0'+rev))
	data := s.asset("/data"+tag, makeZip(t, map[string]string{"dat/descript/ru/items.txt": "рус" + tag}))
	v := Version{Upstream: up, RuRevision: rev, Channel: "stable", RuData: &data,
		RuFull: map[string]Asset{}, Official: map[string]Asset{}}
	v.Official["windows-tiles"] = s.asset("/off"+up, makeZip(t, map[string]string{
		"soup/crawl.exe": "off", "soup/dat/descript/ru/items.txt": "старое", "soup/dat/a.txt": "a"}))
	if full {
		v.RuFull["windows-tiles"] = s.asset("/full"+tag, makeZip(t, map[string]string{
			"dcss/crawl.exe": "full" + tag, "dcss/dat/a.txt": "a"}))
	}
	s.man.Versions = append(s.man.Versions, v)
	return &s.man.Versions[len(s.man.Versions)-1]
}

func newManager(t *testing.T, s *server) (*Manager, *recorder) {
	rec := &recorder{}
	m, err := New(Config{Root: filepath.Join(t.TempDir(), "корень с пробелом"),
		ManifestURL: s.URL + "/manifest.json", Platform: "windows", Runner: rec})
	if err != nil {
		t.Fatal(err)
	}
	return m, rec
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func refresh(t *testing.T, m *Manager) []Status {
	t.Helper()
	l, err := m.Refresh(context.Background())
	must(t, err)
	return l
}

func install(t *testing.T, m *Manager, up string, dataOnly bool) *Build {
	t.Helper()
	b, err := m.Install(context.Background(), InstallRequest{up, Tiles, dataOnly}, nil)
	must(t, err)
	return b
}

func TestParseManifest(t *testing.T) {
	sha := strings.Repeat("a", 64)
	ok := `{"schema":1,"future":true,"versions":[
	 {"upstream":"0.35.0","channel":"stable","ru_full":{"linux-tiles":{"url":"https://x/y","sha256":"` + sha + `"}}},
	 {"upstream":"0.36-a0","channel":"trunk"},{"upstream":"0.36-a0","channel":"stable"}]}`
	m, err := ParseManifest([]byte(ok))
	must(t, err)
	if len(m.Versions) != 1 {
		t.Fatalf("нестабильные версии должны отбрасываться: %+v", m.Versions)
	}
	for name, bad := range map[string]string{
		"схема":  strings.Replace(ok, `"schema":1`, `"schema":2`, 1),
		"json":   ok[:20],
		"sha256": strings.Replace(ok, sha, "zz", 1),
		"http":   strings.Replace(ok, "https://", "http://", 1),
	} {
		if _, err := ParseManifest([]byte(bad)); err == nil {
			t.Errorf("%s: ожидалась ошибка", name)
		}
	}
}

func TestCompareVersions(t *testing.T) {
	if CompareVersions("0.35.0", "0.4.1") <= 0 || CompareVersions("0.35.1", "0.35.1") != 0 {
		t.Fatal("версии сравниваются по числам")
	}
}

func TestInstallLaunchRollback(t *testing.T) {
	s := newServer(t)
	s.release(t, "0.35.0", 1, true)
	m, rec := newManager(t, s)
	l := refresh(t, m)
	if len(l) != 1 || l[0].Installed != nil || !l[0].HasFull {
		t.Fatalf("список: %+v", l)
	}
	if err := m.Launch(LaunchRequest{Upstream: "0.35.0", Mode: Tiles}); !errors.Is(err, ErrNotInstalled) {
		t.Fatalf("запуск до установки: %v", err)
	}
	var last int64
	b, err := m.Install(context.Background(), InstallRequest{"0.35.0", Tiles, false},
		func(_ string, done, _ int64) { last = max(last, done) })
	must(t, err)
	if b.ID != "ru1" || b.Kind != Full || b.Binary != "dcss/crawl.exe" || last == 0 {
		t.Fatalf("копия: %+v, прогресс %d", b, last)
	}

	must(t, m.Launch(LaunchRequest{Upstream: "0.35.0", Mode: Tiles}))
	c := rec.got[0]
	user := filepath.Join(m.cfg.Root, "userdata", "0.35.0")
	want := []string{"-dir", user, "-rc", filepath.Join(user, "init.txt"), "-extra-opt-last", "language=ru"}
	if strings.Join(c.Args, "|") != strings.Join(want, "|") || c.Terminal {
		t.Fatalf("команда: %+v", c)
	}
	must(t, m.Launch(LaunchRequest{Upstream: "0.35.0", Mode: Tiles, Lang: "en"}))
	if got := rec.got[1].Args[5]; got != "language=en" {
		t.Fatal(got)
	}
	if err := m.Launch(LaunchRequest{Upstream: "0.35.0", Mode: Tiles, Lang: "x"}); err == nil {
		t.Fatal("неизвестный язык принят")
	}

	if err := m.Rollback("0.35.0", Tiles); !errors.Is(err, ErrNoPrevious) {
		t.Fatalf("откат без предыдущей: %v", err)
	}
	s.release(t, "0.35.0", 2, true)
	if l = refresh(t, m); !l[0].UpdateAvailable {
		t.Fatal("обновление не замечено")
	}
	install(t, m, "0.35.0", false)
	must(t, m.Rollback("0.35.0", Tiles))
	l, _ = m.List()
	if l[0].Installed.ID != "ru1" || l[0].Previous.ID != "ru2" {
		t.Fatalf("после отката: %+v", l[0])
	}
	// Третья ревизия вытесняет самую старую копию с диска.
	must(t, m.Rollback("0.35.0", Tiles))
	s.release(t, "0.35.0", 3, true)
	refresh(t, m)
	install(t, m, "0.35.0", false)
	dir := m.store.slotDir("0.35.0", Tiles)
	names, _ := os.ReadDir(dir)
	if len(names) != 2 || names[0].Name() != "ru2" || names[1].Name() != "ru3" {
		t.Fatalf("на диске: %v", names)
	}
}

func TestChecksumMismatchChangesNothing(t *testing.T) {
	s := newServer(t)
	s.release(t, "0.35.0", 1, true)
	m, _ := newManager(t, s)
	refresh(t, m)
	install(t, m, "0.35.0", false)
	s.release(t, "0.35.0", 2, true)
	s.files["/full0.35.0-2"] = []byte("подмена")
	refresh(t, m)
	_, err := m.Install(context.Background(), InstallRequest{"0.35.0", Tiles, false}, nil)
	if !errors.Is(err, ErrChecksum) {
		t.Fatalf("ожидалась ошибка суммы: %v", err)
	}
	l, _ := m.List()
	if l[0].Installed.ID != "ru1" {
		t.Fatalf("текущая копия изменилась: %+v", l[0].Installed)
	}
	cache, _ := os.ReadDir(m.store.cacheDir())
	if len(cache) != 1 {
		t.Fatalf("в кэше остался непроверенный файл: %v", cache)
	}
}

func TestDataOnlyFallbackAndUpgradeToFull(t *testing.T) {
	s := newServer(t)
	s.release(t, "0.35.0", 1, false)
	m, _ := newManager(t, s)
	refresh(t, m)
	b := install(t, m, "0.35.0", false)
	if b.Kind != DataOnly {
		t.Fatalf("ожидался режим описаний: %+v", b)
	}
	f := filepath.Join(m.store.slotDir("0.35.0", Tiles), b.ID, "soup/dat/descript/ru/items.txt")
	if got, _ := os.ReadFile(f); string(got) != "рус0.35.0-1" {
		t.Fatalf("описания не заменены: %q", got)
	}
	s.man.Versions = nil
	s.release(t, "0.35.0", 1, true)
	if l := refresh(t, m); !l[0].UpdateAvailable {
		t.Fatal("переход на полную сборку не предложен")
	}
	if b = install(t, m, "0.35.0", true); b.Kind != DataOnly {
		t.Fatal("явный режим описаний проигнорирован")
	}
}

func TestUnavailable(t *testing.T) {
	s := newServer(t)
	m, _ := newManager(t, s)
	_, err := m.Install(context.Background(), InstallRequest{"0.35.0", Tiles, false}, nil)
	if !errors.Is(err, ErrNoManifest) {
		t.Fatal(err)
	}
	s.release(t, "0.35.0", 1, true)
	refresh(t, m)
	for _, r := range []InstallRequest{{"9.9.9", Tiles, false}, {"0.35.0", Console, false}} {
		if _, err := m.Install(context.Background(), r, nil); !errors.Is(err, ErrUnavailable) {
			t.Errorf("%+v: %v", r, err)
		}
	}
}

func TestOfflineUsesCachedManifest(t *testing.T) {
	s := newServer(t)
	s.release(t, "0.35.0", 1, true)
	m, _ := newManager(t, s)
	refresh(t, m)
	s.Close()
	l, err := m.Refresh(context.Background())
	if err == nil || len(l) != 1 {
		t.Fatalf("нужны и список, и ошибка сети: %v %v", l, err)
	}
}

func TestUninstallKeepsSaves(t *testing.T) {
	s := newServer(t)
	s.release(t, "0.35.0", 1, true)
	m, _ := newManager(t, s)
	refresh(t, m)
	install(t, m, "0.35.0", false)
	save := filepath.Join(m.store.userDir("0.35.0"), "saves", "Игрок.cs")
	must(t, os.MkdirAll(filepath.Dir(save), 0o755))
	must(t, os.WriteFile(save, []byte("x"), 0o644))
	must(t, m.Uninstall("0.35.0", Tiles, false))
	if _, err := os.Stat(save); err != nil {
		t.Fatal("сохранение удалено без просьбы")
	}
	if err := m.Uninstall("0.35.0", Tiles, true); !errors.Is(err, ErrNotInstalled) {
		t.Fatal(err)
	}
	install(t, m, "0.35.0", false)
	must(t, m.Uninstall("0.35.0", Tiles, true))
	if _, err := os.Stat(save); err == nil {
		t.Fatal("сохранение не удалено по просьбе")
	}
	if err := m.Uninstall("../../x", Tiles, true); !errors.Is(err, ErrNotInstalled) {
		t.Fatal(err)
	}
}

func TestExtractZipRejectsEscapes(t *testing.T) {
	for _, files := range []map[string]string{
		{"../evil": "x"}, {"/abs": "x"}, {`a\..\b`: "x"},
		{"a/l": "link:../../x"}, {"l": "link:/etc/passwd"},
	} {
		dir := t.TempDir()
		z := filepath.Join(dir, "a.zip")
		must(t, os.WriteFile(z, makeZip(t, files), 0o644))
		if err := extractZip(z, filepath.Join(dir, "out")); err == nil {
			t.Errorf("принят опасный архив %v", files)
		}
	}
}

func TestExtractZipModesAndLinks(t *testing.T) {
	dir := t.TempDir()
	z := filepath.Join(dir, "a.zip")
	must(t, os.WriteFile(z, makeZip(t, map[string]string{"p/crawl": "x", "p/t.txt": "y", "p/l": "link:t.txt"}), 0o644))
	out := filepath.Join(dir, "out")
	must(t, extractZip(z, out))
	fi, err := os.Stat(filepath.Join(out, "p/crawl"))
	must(t, err)
	if HostPlatform() != "windows" && fi.Mode()&0o100 == 0 {
		t.Fatal("потерян бит запуска")
	}
	if b, err := os.ReadFile(filepath.Join(out, "p/l")); err != nil || string(b) != "y" {
		t.Fatal(string(b), err)
	}
}

// Проверка на настоящих пакетах: DCSS_RU_REAL_PACKAGES=<каталог с файлами релиза>.
func TestRealPackageLayouts(t *testing.T) {
	dir := os.Getenv("DCSS_RU_REAL_PACKAGES")
	if dir == "" {
		t.Skip("DCSS_RU_REAL_PACKAGES не задан")
	}
	for platform, name := range map[string]string{
		"windows": "dcss-0.35.0-win32-tiles.zip", "macos": "dcss-0.35.0-macos-tiles-universal.zip",
		"linux": "dcss-0.35.0-linux-console.compat.x86_64.AppImage",
	} {
		out := t.TempDir()
		var err error
		if platform == "linux" {
			err = extractAppImage(context.Background(), filepath.Join(dir, name), out)
		} else {
			err = extractZip(filepath.Join(dir, name), out)
		}
		must(t, err)
		bin, err := findOne(out, binaryPatterns[platform])
		must(t, err)
		dat, err := findOne(out, dataPatterns)
		must(t, err)
		t.Log(platform, bin, dat)
		if _, err := os.Stat(filepath.Join(out, dat, "descript", "ru", "monsters.txt")); err != nil {
			t.Error(platform, err)
		}
	}
}
