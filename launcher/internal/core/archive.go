// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"archive/zip"
	"bytes"
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path"
	"path/filepath"
	"sort"
	"strings"
)

// extractZip распаковывает архив в dst. Пути и ссылки за пределы dst
// отвергаются.
func extractZip(archive, dst string) error {
	z, err := zip.OpenReader(archive)
	if err != nil {
		return fmt.Errorf("архив повреждён: %w", err)
	}
	defer z.Close()
	type link struct{ name, target string }
	var links []link
	for _, f := range z.File {
		name := strings.TrimSuffix(f.Name, "/")
		if name == "" || !filepath.IsLocal(filepath.FromSlash(name)) || strings.Contains(name, `\`) {
			return fmt.Errorf("недопустимый путь в архиве: %q", f.Name)
		}
		out := filepath.Join(dst, filepath.FromSlash(name))
		if f.FileInfo().IsDir() {
			if err := os.MkdirAll(out, 0o755); err != nil {
				return err
			}
			continue
		}
		if err := os.MkdirAll(filepath.Dir(out), 0o755); err != nil {
			return err
		}
		r, err := f.Open()
		if err != nil {
			return err
		}
		if f.Mode()&os.ModeSymlink != 0 {
			b, err := io.ReadAll(io.LimitReader(r, 4096))
			r.Close()
			if err != nil {
				return err
			}
			target := string(b)
			if path.IsAbs(target) || !filepath.IsLocal(filepath.FromSlash(path.Join(path.Dir(name), target))) {
				return fmt.Errorf("ссылка ведёт за пределы архива: %q", f.Name)
			}
			links = append(links, link{out, target})
			continue
		}
		perm := os.FileMode(0o644)
		if f.Mode()&0o111 != 0 {
			perm = 0o755
		}
		w, err := os.OpenFile(out, os.O_CREATE|os.O_EXCL|os.O_WRONLY, perm)
		if err != nil {
			r.Close()
			return err
		}
		_, err = io.Copy(w, r)
		r.Close()
		if cerr := w.Close(); err == nil {
			err = cerr
		}
		if err != nil {
			return err
		}
	}
	// Ссылки в конце, чтобы через них нельзя было писать файлы.
	for _, l := range links {
		if err := os.Symlink(l.target, l.name); err != nil {
			return err
		}
	}
	return nil
}

// extractAppImage вызывает встроенную распаковку AppImage. Сумма файла к
// этому моменту уже проверена.
func extractAppImage(ctx context.Context, image, dst string) error {
	exe := filepath.Join(dst, "package.AppImage")
	if err := copyFile(image, exe, 0o755); err != nil {
		return err
	}
	defer os.Remove(exe)
	cmd := exec.CommandContext(ctx, exe, "--appimage-extract")
	cmd.Dir = dst
	if out, err := cmd.CombinedOutput(); err != nil {
		return fmt.Errorf("не удалось распаковать AppImage: %w: %s", err, lastLine(out))
	}
	return nil
}

func lastLine(b []byte) string {
	b = bytes.TrimSpace(b)
	return string(b[bytes.LastIndexByte(b, '\n')+1:])
}

func copyFile(src, dst string, perm os.FileMode) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, perm)
	if err != nil {
		return err
	}
	_, err = io.Copy(out, in)
	if cerr := out.Close(); err == nil {
		err = cerr
	}
	return err
}

// Где лежат бинарник и dat/ в распакованных пакетах (проверено на 0.35.0).
var (
	binaryPatterns = map[string][]string{
		"linux":   {"*/crawl", "squashfs-root/AppRun"},
		"windows": {"*/crawl.exe"},
		"macos":   {"*.app/Contents/MacOS/Dungeon Crawl Stone Soup*", "*/crawl"},
	}
	dataPatterns = []string{"squashfs-root/usr/dat", "*.app/Contents/Resources/dat", "*/dat"}
)

func findOne(root string, patterns []string) (string, error) {
	for _, p := range patterns {
		m, err := filepath.Glob(filepath.Join(root, filepath.FromSlash(p)))
		if err != nil {
			return "", err
		}
		if len(m) > 0 {
			sort.Strings(m)
			rel, err := filepath.Rel(root, m[0])
			return filepath.ToSlash(rel), err
		}
	}
	return "", fmt.Errorf("неожиданное содержимое пакета, не найдено: %s", strings.Join(patterns, ", "))
}

// overlayData кладёт ru_data (архив с каталогом dat/) поверх данных пакета.
func overlayData(archive, buildDir, scratch string) error {
	dat, err := findOne(buildDir, dataPatterns)
	if err != nil {
		return err
	}
	if err := extractZip(archive, scratch); err != nil {
		return err
	}
	from := filepath.Join(scratch, "dat")
	to := filepath.Join(buildDir, filepath.FromSlash(dat))
	return filepath.WalkDir(from, func(p string, d os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(from, p)
		if err != nil {
			return err
		}
		if d.IsDir() {
			return os.MkdirAll(filepath.Join(to, rel), 0o755)
		}
		return copyFile(p, filepath.Join(to, rel), 0o644)
	})
}
