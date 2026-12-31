// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"os/exec"
	"syscall"
)

const createNewConsole = 0x00000010

func prepareProcess(cmd *exec.Cmd, terminal bool) {
	if terminal {
		cmd.SysProcAttr = &syscall.SysProcAttr{CreationFlags: createNewConsole}
		cmd.Stdout, cmd.Stderr = nil, nil
	}
}
