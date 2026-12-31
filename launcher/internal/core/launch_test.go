// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func TestParseMissingLibs(t *testing.T) {
	out := `
	linux-vdso.so.1 (0x00007fff)
	libSDL2_image-2.0.so.0 => not found
	libSDL2-2.0.so.0 => /usr/lib/libSDL2-2.0.so.0 (0x00007f)
	libfreetype.so.6 => not found
`
	got := ParseMissingLibs(out)
	if len(got) != 2 || got[0] != "libSDL2_image-2.0.so.0" || got[1] != "libfreetype.so.6" {
		t.Fatalf("unexpected missing libs: %v", got)
	}
	err := FormatMissingLibsError(got)
	if err == nil || !strings.Contains(err.Error(), "sudo pacman -S --needed sdl2_image freetype2") {
		t.Fatalf("unexpected error: %v", err)
	}
	if !strings.Contains(err.Error(), "sudo apt install libsdl2-image-2.0-0 libfreetype6") {
		t.Fatalf("missing apt hint: %v", err)
	}
}

func TestOSRunnerCapturesEarlyCrash(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("uses /bin/sh")
	}
	logPath := filepath.Join(t.TempDir(), "launch.log")
	r := OSRunner{StartupCheck: 500 * time.Millisecond}
	err := r.Start(Command{
		Path:    "/bin/sh",
		Args:    []string{"-c", "echo 'Could not find font DejaVuSans.ttf' >&2; exit 1"},
		LogPath: logPath,
	})
	if err == nil {
		t.Fatal("expected error on early crash")
	}
	if !strings.Contains(err.Error(), "Could not find font") {
		t.Fatalf("expected stderr in error, got: %v", err)
	}
	raw, readErr := os.ReadFile(logPath)
	if readErr != nil || !strings.Contains(string(raw), "Could not find font") {
		t.Fatalf("expected launch.log to contain stderr, err=%v raw=%q", readErr, string(raw))
	}
}

func TestSanitizeInitFonts(t *testing.T) {
	dir := t.TempDir()
	existingFont := filepath.Join(dir, "Custom.ttf")
	if err := os.WriteFile(existingFont, []byte("ttf"), 0o644); err != nil {
		t.Fatal(err)
	}
	missingFont := filepath.Join(dir, "ru4", "dat", "tiles", "DejaVuSansMono.ttf")
	rc := filepath.Join(dir, "init.txt")
	content := strings.Join([]string{
		"# user config",
		"autofight_stop = 50",
		"# dcss-ru fonts",
		"tile_font_crt_file = " + existingFont,
		"tile_font_msg_file = " + missingFont,
		"",
		"tile_font_stat_file = " + missingFont,
		"tile_font_lbl_file = " + existingFont,
		"",
	}, "\n")
	if err := os.WriteFile(rc, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := sanitizeInitFonts(rc); err != nil {
		t.Fatal(err)
	}
	gotBytes, err := os.ReadFile(rc)
	if err != nil {
		t.Fatal(err)
	}
	got := string(gotBytes)
	if strings.Contains(got, "# dcss-ru fonts") {
		t.Fatalf("expected # dcss-ru fonts block removed, got:\n%s", got)
	}
	if strings.Contains(got, missingFont) {
		t.Fatalf("expected missing font line removed, got:\n%s", got)
	}
	if !strings.Contains(got, "autofight_stop = 50") {
		t.Fatalf("expected user setting preserved, got:\n%s", got)
	}
	if !strings.Contains(got, "tile_font_lbl_file = "+existingFont) {
		t.Fatalf("expected valid custom font preserved, got:\n%s", got)
	}
}
