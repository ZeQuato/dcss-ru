// SPDX-License-Identifier: GPL-2.0-or-later

// Служебная командная строка без Fyne и cgo: для тестов и CI.
package main

import (
	"context"
	"errors"
	"fmt"
	"os"

	"github.com/ZeQuato/dcss-ru/launcher/internal/cli"
	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
)

func main() {
	g, err := cli.ParseGlobals(os.Args[1:], os.Stderr)
	if err != nil {
		os.Exit(2)
	}
	c, err := core.New(g.Config)
	if err == nil {
		err = cli.Run(context.Background(), c, g.Rest, os.Stdout, os.Stderr)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "ошибка:", err)
		if errors.Is(err, cli.ErrUsage) {
			os.Exit(2)
		}
		os.Exit(1)
	}
}
