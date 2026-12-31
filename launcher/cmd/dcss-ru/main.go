// SPDX-License-Identifier: GPL-2.0-or-later

// Лаунчер: без команды открывает окно, с командой работает как dcss-ru-cli.
package main

import (
	"context"
	"errors"
	"fmt"
	"os"

	"fyne.io/fyne/v2/app"

	"github.com/ZeQuato/dcss-ru/launcher/internal/cli"
	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
	"github.com/ZeQuato/dcss-ru/launcher/internal/ui"
)

func main() {
	g, err := cli.ParseGlobals(os.Args[1:], os.Stderr)
	if err != nil {
		os.Exit(2)
	}
	c, err := core.New(g.Config)
	if err != nil {
		fmt.Fprintln(os.Stderr, "ошибка:", err)
		os.Exit(1)
	}
	if len(g.Rest) > 0 {
		if err := cli.Run(context.Background(), c, g.Rest, os.Stdout, os.Stderr); err != nil {
			fmt.Fprintln(os.Stderr, "ошибка:", err)
			if errors.Is(err, cli.ErrUsage) {
				os.Exit(2)
			}
			os.Exit(1)
		}
		return
	}
	w := ui.New(app.NewWithID("io.github.zequato.dcss-ru"), c)
	w.Model.Refresh()
	w.Win.ShowAndRun()
}
