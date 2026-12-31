// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// Fetcher открывает адрес. Подменяется в тестах.
type Fetcher interface {
	// Fetch возвращает тело и размер (0, если неизвестен).
	Fetch(ctx context.Context, url string) (io.ReadCloser, int64, error)
}

// HTTPFetcher скачивает по http(s) и читает локальные файлы (для тестов).
type HTTPFetcher struct{ Client *http.Client }

// NewHTTPFetcher создаёт загрузчик с разумными тайм-аутами на соединение.
func NewHTTPFetcher() *HTTPFetcher {
	t := http.DefaultTransport.(*http.Transport).Clone()
	t.ResponseHeaderTimeout = 30 * time.Second
	return &HTTPFetcher{Client: &http.Client{Transport: t}}
}

func (f *HTTPFetcher) Fetch(ctx context.Context, url string) (io.ReadCloser, int64, error) {
	if !strings.Contains(url, "://") {
		file, err := os.Open(url)
		return file, 0, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return nil, 0, err
	}
	resp, err := f.Client.Do(req)
	if err != nil {
		return nil, 0, err
	}
	if resp.StatusCode != http.StatusOK {
		resp.Body.Close()
		return nil, 0, fmt.Errorf("сервер ответил %s на %s", resp.Status, url)
	}
	return resp.Body, max(resp.ContentLength, 0), nil
}

type countingWriter struct {
	done, total int64
	stage       string
	p           Progress
}

func (c *countingWriter) Write(b []byte) (int, error) {
	c.done += int64(len(b))
	if c.p != nil {
		c.p(c.stage, c.done, c.total)
	}
	return len(b), nil
}

// download кладёт файл в cacheDir под именем sha256 и проверяет сумму.
// Повторный вызов использует кэш, если сумма всё ещё верна.
func download(ctx context.Context, f Fetcher, a Asset, cacheDir, stage string, p Progress) (string, error) {
	if err := os.MkdirAll(cacheDir, 0o755); err != nil {
		return "", err
	}
	dst := filepath.Join(cacheDir, a.SHA256)
	if sum, err := fileSHA256(dst); err == nil && sum == a.SHA256 {
		return dst, nil
	}
	body, size, err := f.Fetch(ctx, a.URL)
	if err != nil {
		return "", fmt.Errorf("не удалось скачать: %w", err)
	}
	defer body.Close()
	if size == 0 {
		size = a.Size
	}
	tmp, err := os.CreateTemp(cacheDir, "part-*")
	if err != nil {
		return "", err
	}
	defer os.Remove(tmp.Name())
	h := sha256.New()
	_, err = io.Copy(io.MultiWriter(tmp, h, &countingWriter{total: size, stage: stage, p: p}), body)
	if cerr := tmp.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		return "", fmt.Errorf("загрузка прервана: %w", err)
	}
	if hex.EncodeToString(h.Sum(nil)) != a.SHA256 {
		return "", fmt.Errorf("%w: %s", ErrChecksum, a.URL)
	}
	return dst, os.Rename(tmp.Name(), dst)
}

func fileSHA256(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
