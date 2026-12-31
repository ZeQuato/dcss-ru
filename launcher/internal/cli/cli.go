// SPDX-License-Identifier: GPL-2.0-or-later

// Package cli это служебная командная строка для тестов и CI.
package cli

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"

	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
)

const usage = `использование: dcss-ru [--root DIR] [--manifest URL|ФАЙЛ] <команда>

  list                                          версии и состояние
  install <версия> [--mode tiles|console] [--data-only]
  launch <версия> [--mode ...] [--lang ru|en]
  update                                        загрузить список и показать обновления
  rollback <версия> [--mode ...]
  uninstall <версия> [--mode ...] [--remove-saves]
`

// ErrUsage означает неверные аргументы (код выхода 2).
var ErrUsage = errors.New("неверные аргументы")

// Globals это общие флаги окна и командной строки.
type Globals struct {
	Config core.Config
	Rest   []string
}

// ParseGlobals разбирает флаги до имени команды.
func ParseGlobals(args []string, errOut io.Writer) (Globals, error) {
	var g Globals
	fs := flag.NewFlagSet("dcss-ru", flag.ContinueOnError)
	fs.SetOutput(errOut)
	fs.Usage = func() { fmt.Fprint(errOut, usage) }
	fs.StringVar(&g.Config.Root, "root", "", "каталог лаунчера")
	fs.StringVar(&g.Config.ManifestURL, "manifest", "", "адрес или файл манифеста")
	if err := fs.Parse(args); err != nil {
		return g, ErrUsage
	}
	g.Rest = fs.Args()
	return g, nil
}

// Run выполняет одну команду.
func Run(ctx context.Context, c core.Core, args []string, out, errOut io.Writer) error {
	if len(args) == 0 {
		fmt.Fprint(errOut, usage)
		return ErrUsage
	}
	cmd, args := args[0], args[1:]
	switch cmd {
	case "list", "update":
		if len(args) != 0 {
			return ErrUsage
		}
		l, err := c.Refresh(ctx)
		if err != nil {
			if len(l) == 0 {
				return err
			}
			fmt.Fprintln(errOut, "предупреждение:", err)
		}
		for _, s := range l {
			if cmd == "list" || s.UpdateAvailable {
				fmt.Fprintf(out, "%s\t%s\t%s\n", s.Upstream, s.Mode, Describe(s))
			}
		}
		return nil
	case "install", "launch", "rollback", "uninstall":
	default:
		fmt.Fprint(errOut, usage)
		return ErrUsage
	}

	if len(args) == 0 {
		return ErrUsage
	}
	version := args[0]
	fs := flag.NewFlagSet(cmd, flag.ContinueOnError)
	fs.SetOutput(errOut)
	modeFlag := fs.String("mode", "tiles", "tiles или console")
	dataOnly, removeSaves, lang := new(bool), new(bool), new(string)
	switch cmd {
	case "install":
		dataOnly = fs.Bool("data-only", false, "только описания")
	case "launch":
		lang = fs.String("lang", "ru", "ru или en")
	case "uninstall":
		removeSaves = fs.Bool("remove-saves", false, "удалить и сохранения")
	}
	if err := fs.Parse(args[1:]); err != nil || fs.NArg() != 0 {
		return ErrUsage
	}
	mode, err := core.ParseMode(*modeFlag)
	if err != nil {
		return err
	}

	switch cmd {
	case "install":
		if _, err := c.Refresh(ctx); err != nil {
			fmt.Fprintln(errOut, "предупреждение:", err)
		}
		b, err := c.Install(ctx, core.InstallRequest{Upstream: version, Mode: mode, DataOnly: *dataOnly}, nil)
		if err != nil {
			return err
		}
		if b.Kind == core.DataOnly && !*dataOnly {
			fmt.Fprintln(errOut, "Полной русской сборки нет, установлен режим «только описания».")
		}
		fmt.Fprintf(out, "установлено %s %s %s\n", version, mode, b.ID)
		return nil
	case "launch":
		return c.Launch(core.LaunchRequest{Upstream: version, Mode: mode, Lang: *lang})
	case "rollback":
		return c.Rollback(version, mode)
	default:
		return c.Uninstall(version, mode, *removeSaves)
	}
}

// Describe это состояние одной строкой, общее для окна и командной строки.
func Describe(s core.Status) string {
	if s.Installed == nil {
		if s.HasFull {
			return "доступна"
		}
		return "доступна, только описания"
	}
	text := "установлена"
	if s.Installed.Kind == core.DataOnly {
		text += ", только описания"
	}
	text += fmt.Sprintf(", ревизия %d", s.Installed.RuRevision)
	if s.UpdateAvailable {
		text += ", есть обновление"
	}
	return text
}
