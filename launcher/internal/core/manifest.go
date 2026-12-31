// SPDX-License-Identifier: GPL-2.0-or-later

// Package core это ядро лаунчера без GUI. Окно и командная строка вызывают
// только интерфейс Core.
package core

import (
	"encoding/json"
	"fmt"
	"net/url"
	"regexp"
	"runtime"
	"strconv"
	"strings"
)

// ManifestSchema это поддерживаемая версия схемы manifest.json.
const ManifestSchema = 1

// DefaultManifestURL указывает на manifest.json последнего релиза.
const DefaultManifestURL = "https://github.com/ZeQuato/dcss-ru/releases/latest/download/manifest.json"

// Mode это вариант игры.
type Mode string

const (
	Tiles   Mode = "tiles"
	Console Mode = "console"
)

// ParseMode разбирает режим из командной строки.
func ParseMode(s string) (Mode, error) {
	switch m := Mode(s); m {
	case Tiles, Console:
		return m, nil
	}
	return "", fmt.Errorf("неизвестный режим %q, нужен tiles или console", s)
}

// Asset это скачиваемый файл.
type Asset struct {
	URL    string `json:"url"`
	SHA256 string `json:"sha256"`
	Size   int64  `json:"size,omitempty"`
}

// Version это одна запись manifest.json. Ключи Official и RuFull имеют вид
// "<платформа>-<режим>", например "linux-tiles".
type Version struct {
	Upstream   string             `json:"upstream"`
	RuRevision int                `json:"ru_revision"`
	Channel    string             `json:"channel"`
	Official   map[string]Asset   `json:"official"`
	RuFull     map[string]Asset   `json:"ru_full"`
	RuData     *Asset             `json:"ru_data,omitempty"`
	Source     *Asset             `json:"source,omitempty"`
	Coverage   map[string]float64 `json:"coverage,omitempty"`
}

// Manifest это корень manifest.json.
type Manifest struct {
	Schema    int       `json:"schema"`
	Generated string    `json:"generated"`
	Versions  []Version `json:"versions"`
}

var (
	stableRe = regexp.MustCompile(`^\d+\.\d+\.\d+$`)
	shaRe    = regexp.MustCompile(`^[0-9a-f]{64}$`)
)

// ParseManifest разбирает и проверяет манифест. Незнакомые поля допустимы,
// незнакомая схема нет. Нестабильные версии отбрасываются.
func ParseManifest(data []byte) (*Manifest, error) {
	var m Manifest
	if err := json.Unmarshal(data, &m); err != nil {
		return nil, fmt.Errorf("манифест повреждён: %w", err)
	}
	if m.Schema != ManifestSchema {
		return nil, fmt.Errorf("схема манифеста %d не поддерживается, обновите лаунчер", m.Schema)
	}
	keep := m.Versions[:0]
	for _, v := range m.Versions {
		if v.Channel != "stable" || !stableRe.MatchString(v.Upstream) {
			continue
		}
		for _, set := range []map[string]Asset{v.Official, v.RuFull} {
			for key, a := range set {
				if err := a.check(); err != nil {
					return nil, fmt.Errorf("%s %s: %w", v.Upstream, key, err)
				}
			}
		}
		if v.RuData != nil {
			if err := v.RuData.check(); err != nil {
				return nil, fmt.Errorf("%s ru_data: %w", v.Upstream, err)
			}
		}
		keep = append(keep, v)
	}
	m.Versions = keep
	return &m, nil
}

func (a Asset) check() error {
	if !shaRe.MatchString(a.SHA256) {
		return fmt.Errorf("неверный sha256 %q", a.SHA256)
	}
	u, err := url.Parse(a.URL)
	if err != nil || u.Host == "" {
		return fmt.Errorf("неверный адрес %q", a.URL)
	}
	// http разрешён только для локальных тестов.
	if u.Scheme != "https" && !(u.Scheme == "http" && u.Hostname() == "127.0.0.1") {
		return fmt.Errorf("адрес не https: %q", a.URL)
	}
	return nil
}

// Latest возвращает запись с наибольшей ru-ревизией для версии upstream.
func (m *Manifest) Latest(upstream string) *Version {
	var best *Version
	for i := range m.Versions {
		v := &m.Versions[i]
		if v.Upstream == upstream && (best == nil || v.RuRevision > best.RuRevision) {
			best = v
		}
	}
	return best
}

// CompareVersions сравнивает "0.35.0" и "0.4.1" по числам.
func CompareVersions(a, b string) int {
	x, y := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < len(x) && i < len(y); i++ {
		n, _ := strconv.Atoi(x[i])
		k, _ := strconv.Atoi(y[i])
		if n != k {
			if n < k {
				return -1
			}
			return 1
		}
	}
	return len(x) - len(y)
}

// HostPlatform возвращает linux, windows или macos.
func HostPlatform() string {
	if runtime.GOOS == "darwin" {
		return "macos"
	}
	return runtime.GOOS
}

// AssetKey строит ключ словарей Official и RuFull.
func AssetKey(platform string, m Mode) string { return platform + "-" + string(m) }
