// SPDX-License-Identifier: GPL-2.0-or-later

//go:build !windows

package core

import "os/exec"

func prepareProcess(*exec.Cmd, bool) {}
