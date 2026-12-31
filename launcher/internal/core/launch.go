// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"fmt"
	"os"
	"os/exec"
	"runtime"
)

// Command это подготовленный запуск игры.
type Command struct {
	Path     string
	Args     []string
	Dir      string
	Terminal bool // консольной версии нужно окно терминала
}

// Runner запускает команду. Подменяется в тестах.
type Runner interface{ Start(c Command) error }

// OSRunner запускает настоящий процесс и не ждёт его.
type OSRunner struct{}

// Терминалы Linux и ключ, после которого идёт команда.
var terminals = [][]string{
	{"x-terminal-emulator", "-e"}, {"konsole", "-e"}, {"gnome-terminal", "--"},
	{"alacritty", "-e"}, {"kitty"}, {"foot"}, {"xfce4-terminal", "-x"}, {"xterm", "-e"},
}

func (OSRunner) Start(c Command) error {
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
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
	prepareProcess(cmd, c.Terminal)
	if err := cmd.Start(); err != nil {
		return fmt.Errorf("не удалось запустить игру: %w", err)
	}
	go func() { _ = cmd.Wait() }()
	return nil
}
