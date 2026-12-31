// SPDX-License-Identifier: GPL-2.0-or-later

package ui

import (
	"context"
	"testing"

	"fyne.io/fyne/v2/test"

	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
)

type stub struct{ installed *core.Build }

func (s *stub) List() ([]core.Status, error) {
	return []core.Status{{Upstream: "0.35.0", Mode: core.Tiles, HasFull: true, RuRevision: 1, Installed: s.installed}}, nil
}
func (s *stub) Refresh(context.Context) ([]core.Status, error) { return s.List() }
func (s *stub) Install(context.Context, core.InstallRequest, core.Progress) (*core.Build, error) {
	s.installed = &core.Build{ID: "ru1", Kind: core.Full, RuRevision: 1}
	return s.installed, nil
}
func (s *stub) Launch(core.LaunchRequest) error         { return nil }
func (s *stub) Rollback(string, core.Mode) error        { return nil }
func (s *stub) Uninstall(string, core.Mode, bool) error { return nil }

func TestWindowInstallButton(t *testing.T) {
	w := New(test.NewTempApp(t), &stub{})
	if !w.install.Disabled() || !w.play.Disabled() {
		t.Fatal("до загрузки списка кнопки должны быть выключены")
	}
	w.Model.Refresh()
	w.Model.Wait()
	w.render(w.Model.Snapshot())
	if w.versions.Selected != "0.35.0" || w.install.Disabled() {
		t.Fatalf("список не показан: %q", w.versions.Selected)
	}
	test.Tap(w.install)
	w.Model.Wait()
	w.render(w.Model.Snapshot())
	if w.play.Disabled() || !w.install.Disabled() {
		t.Fatal("после установки должна работать кнопка «Играть»")
	}
}
