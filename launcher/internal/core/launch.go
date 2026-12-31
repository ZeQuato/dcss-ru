// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"bytes"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"
)

// Command это подготовленный запуск игры.
type Command struct {
	Path     string
	Args     []string
	Dir      string
	Terminal bool   // консольной версии нужно окно терминала
	LogPath  string // куда писать stdout/stderr игры (если не пусто)
}

// Runner запускает команду. Подменяется в тестах.
type Runner interface{ Start(c Command) error }

// OSRunner запускает настоящий процесс, проверяет библиотеки на Linux
// и ловит раннее падение в первые секунды.
type OSRunner struct {
	// StartupCheck задаёт окно ожидания раннего падения; 0 означает 1.5 сек.
	StartupCheck time.Duration
}

// Терминалы Linux и ключ, после которого идёт команда.
var terminals = [][]string{
	{"x-terminal-emulator", "-e"}, {"konsole", "-e"}, {"gnome-terminal", "--"},
	{"alacritty", "-e"}, {"kitty"}, {"foot"}, {"xfce4-terminal", "-x"}, {"xterm", "-e"},
}

type distroPkgs struct{ arch, deb, fedora string }

var linuxLibPackages = map[string]distroPkgs{
	"libSDL2_image-2.0.so.0": {arch: "sdl2_image", deb: "libsdl2-image-2.0-0", fedora: "SDL2_image"},
	"libSDL2-2.0.so.0":       {arch: "sdl2", deb: "libsdl2-2.0-0", fedora: "SDL2"},
	"libSDL2_mixer-2.0.so.0": {arch: "sdl2_mixer", deb: "libsdl2-mixer-2.0-0", fedora: "SDL2_mixer"},
	"libfreetype.so.6":       {arch: "freetype2", deb: "libfreetype6", fedora: "freetype"},
	"libpng16.so.16":         {arch: "libpng", deb: "libpng16-16", fedora: "libpng"},
	"libncursesw.so.6":       {arch: "ncurses", deb: "libncursesw6", fedora: "ncurses-libs"},
	"libsqlite3.so.0":        {arch: "sqlite", deb: "libsqlite3-0", fedora: "sqlite-libs"},
	"libz.so.1":              {arch: "zlib", deb: "zlib1g", fedora: "zlib"},
}

// ParseMissingLibs извлекает из вывода ldd имена библиотек с «not found».
func ParseMissingLibs(lddOutput string) []string {
	var missing []string
	seen := map[string]bool{}
	for _, line := range strings.Split(lddOutput, "\n") {
		if !strings.Contains(line, "not found") {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) == 0 {
			continue
		}
		lib := fields[0]
		if !seen[lib] {
			seen[lib] = true
			missing = append(missing, lib)
		}
	}
	sort.Strings(missing)
	return missing
}

// FormatMissingLibsError собирает понятную подсказку с командами установки.
func FormatMissingLibsError(missing []string) error {
	if len(missing) == 0 {
		return nil
	}
	var archPkgs, debPkgs, fedPkgs []string
	seenA, seenD, seenF := map[string]bool{}, map[string]bool{}, map[string]bool{}
	for _, lib := range missing {
		if p, ok := linuxLibPackages[lib]; ok {
			if !seenA[p.arch] {
				seenA[p.arch] = true
				archPkgs = append(archPkgs, p.arch)
			}
			if !seenD[p.deb] {
				seenD[p.deb] = true
				debPkgs = append(debPkgs, p.deb)
			}
			if !seenF[p.fedora] {
				seenF[p.fedora] = true
				fedPkgs = append(fedPkgs, p.fedora)
			}
		}
	}
	var b strings.Builder
	fmt.Fprintf(&b, "не хватает системных библиотек: %s.", strings.Join(missing, ", "))
	if len(archPkgs) > 0 {
		fmt.Fprintf(&b, "\nArch/CachyOS: sudo pacman -S --needed %s", strings.Join(archPkgs, " "))
		fmt.Fprintf(&b, "\nDebian/Ubuntu: sudo apt install %s", strings.Join(debPkgs, " "))
		fmt.Fprintf(&b, "\nFedora: sudo dnf install %s", strings.Join(fedPkgs, " "))
	}
	return fmt.Errorf("%s", b.String())
}

func checkLinuxDeps(binPath string) error {
	if runtime.GOOS != "linux" {
		return nil
	}
	ldd, err := exec.LookPath("ldd")
	if err != nil {
		return nil
	}
	out, _ := exec.Command(ldd, binPath).CombinedOutput()
	return FormatMissingLibsError(ParseMissingLibs(string(out)))
}

type syncBuffer struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (s *syncBuffer) Write(p []byte) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	const maxKeep = 8192
	if s.buf.Len() < maxKeep {
		n := len(p)
		if s.buf.Len()+n > maxKeep {
			n = maxKeep - s.buf.Len()
		}
		s.buf.Write(p[:n])
	}
	return len(p), nil
}

func (s *syncBuffer) String() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return strings.TrimSpace(s.buf.String())
}

func (r OSRunner) Start(c Command) error {
	if err := checkLinuxDeps(c.Path); err != nil {
		return err
	}
	name, args := c.Path, c.Args
	if c.Terminal && runtime.GOOS == "linux" {
		found := false
		for _, t := range terminals {
			if p, err := exec.LookPath(t[0]); err == nil {
				args = append(append(append([]string{}, t[1:]...), c.Path), c.Args...)
				name, found = p, true
				break
			}
		}
		if !found {
			return fmt.Errorf("не найден терминал для консольной версии, запустите вручную: %s", c.Path)
		}
	}
	// TODO(team): macOS: официальный Console.app сам открывает Terminal, но
	// аргументы ему надо передать отдельно. Проверить на живой системе.
	cmd := exec.Command(name, args...)
	cmd.Dir = c.Dir

	var logFile *os.File
	var captured syncBuffer
	if !c.Terminal {
		var writers []io.Writer
		writers = append(writers, &captured)
		if c.LogPath != "" {
			_ = os.MkdirAll(filepath.Dir(c.LogPath), 0o755)
			if f, err := os.OpenFile(c.LogPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644); err == nil {
				logFile = f
				fmt.Fprintf(f, "=== %s ===\n%s %s\n\n",
					time.Now().Format(time.RFC3339), name, strings.Join(args, " "))
				writers = append(writers, f)
			}
		}
		mw := io.MultiWriter(writers...)
		cmd.Stdout, cmd.Stderr = mw, mw
	} else {
		cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	}

	prepareProcess(cmd, c.Terminal)
	if err := cmd.Start(); err != nil {
		if logFile != nil {
			_ = logFile.Close()
		}
		return fmt.Errorf("не удалось запустить игру: %w", err)
	}

	done := make(chan error, 1)
	go func() {
		err := cmd.Wait()
		if logFile != nil {
			if err != nil {
				fmt.Fprintf(logFile, "\n=== завершено с ошибкой: %v ===\n", err)
			}
			_ = logFile.Close()
		}
		done <- err
	}()

	if c.Terminal {
		return nil
	}

	waitWindow := r.StartupCheck
	if waitWindow <= 0 {
		waitWindow = 1500 * time.Millisecond
	}
	select {
	case err := <-done:
		if err != nil {
			detail := lastLines(captured.String(), 6)
			if detail != "" {
				if c.LogPath != "" {
					return fmt.Errorf("игра завершилась с ошибкой (%v): %s (лог: %s)", err, detail, c.LogPath)
				}
				return fmt.Errorf("игра завершилась с ошибкой (%v): %s", err, detail)
			}
			if c.LogPath != "" {
				return fmt.Errorf("игра завершилась сразу после запуска (%v), см. лог: %s", err, c.LogPath)
			}
			return fmt.Errorf("игра завершилась сразу после запуска (%v)", err)
		}
		return nil
	case <-time.After(waitWindow):
		return nil
	}
}

func lastLines(s string, max int) string {
	if s == "" {
		return ""
	}
	lines := strings.Split(s, "\n")
	var nonEmpty []string
	for _, l := range lines {
		l = strings.TrimSpace(l)
		if l != "" {
			nonEmpty = append(nonEmpty, l)
		}
	}
	if len(nonEmpty) > max {
		nonEmpty = nonEmpty[len(nonEmpty)-max:]
	}
	return strings.Join(nonEmpty, " | ")
}
