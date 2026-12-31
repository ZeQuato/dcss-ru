// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
)

// Раскладка каталога лаунчера (docs/INTERFACES.md, раздел 8):
//
//	state.json
//	manifest.json                       последняя удачная копия
//	cache/<sha256>
//	games/<версия>/<режим>/<копия>/
//	userdata/<версия>/                  сохранения и init.txt, общие для копий
type store struct{ root string }

type slot struct {
	Current  *Build `json:"current,omitempty"`
	Previous *Build `json:"previous,omitempty"`
}

type state struct {
	Schema int              `json:"schema"`
	Slots  map[string]*slot `json:"slots"` // "<версия>/<режим>"
}

// DefaultRoot возвращает каталог лаунчера по умолчанию для этой ОС.
func DefaultRoot() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	switch runtime.GOOS {
	case "windows":
		if d := os.Getenv("LOCALAPPDATA"); d != "" {
			return filepath.Join(d, "dcss-ru"), nil
		}
		return filepath.Join(home, "AppData", "Local", "dcss-ru"), nil
	case "darwin":
		return filepath.Join(home, "Library", "Application Support", "dcss-ru"), nil
	}
	if d := os.Getenv("XDG_DATA_HOME"); filepath.IsAbs(d) {
		return filepath.Join(d, "dcss-ru"), nil
	}
	return filepath.Join(home, ".local", "share", "dcss-ru"), nil
}

func slotKey(upstream string, m Mode) string { return upstream + "/" + string(m) }

func (s store) manifestPath() string { return filepath.Join(s.root, "manifest.json") }
func (s store) cacheDir() string     { return filepath.Join(s.root, "cache") }
func (s store) slotDir(upstream string, m Mode) string {
	return filepath.Join(s.root, "games", upstream, string(m))
}
func (s store) userDir(upstream string) string {
	return filepath.Join(s.root, "userdata", upstream)
}

func (s store) load() (*state, error) {
	st := &state{Schema: 1, Slots: map[string]*slot{}}
	b, err := os.ReadFile(filepath.Join(s.root, "state.json"))
	if errors.Is(err, fs.ErrNotExist) {
		return st, nil
	}
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(b, st); err != nil {
		return nil, fmt.Errorf("state.json повреждён: %w", err)
	}
	if st.Schema != 1 {
		return nil, fmt.Errorf("state.json от более новой версии лаунчера (схема %d)", st.Schema)
	}
	if st.Slots == nil {
		st.Slots = map[string]*slot{}
	}
	return st, nil
}

func (s store) save(st *state) error {
	b, err := json.MarshalIndent(st, "", "  ")
	if err != nil {
		return err
	}
	return s.writeAtomic(filepath.Join(s.root, "state.json"), b)
}

func (s store) writeAtomic(path string, b []byte) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, b, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}
