// SPDX-License-Identifier: GPL-2.0-or-later

package model

import (
	"bytes"
	"context"
	"errors"
	"strings"
	"testing"

	"github.com/ZeQuato/dcss-ru/launcher/internal/cli"
	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
)

type fake struct {
	list  []core.Status
	calls []string
	err   error
	block chan struct{}
}

func (f *fake) Refresh(context.Context) ([]core.Status, error) { return f.list, f.err }
func (f *fake) List() ([]core.Status, error)                   { return f.list, nil }
func (f *fake) Install(ctx context.Context, r core.InstallRequest, p core.Progress) (*core.Build, error) {
	f.calls = append(f.calls, "install "+r.Upstream+" "+string(r.Mode))
	if f.block != nil {
		select {
		case <-f.block:
		case <-ctx.Done():
			return nil, ctx.Err()
		}
	}
	if p != nil {
		p("Загрузка", 1, 2)
	}
	if f.err != nil {
		return nil, f.err
	}
	b := &core.Build{ID: "ru1", Kind: core.Full, RuRevision: 1}
	if !f.list[0].HasFull {
		b.Kind = core.DataOnly
	}
	f.list[0].Installed = b
	return b, nil
}
func (f *fake) Launch(r core.LaunchRequest) error {
	f.calls = append(f.calls, "launch "+r.Upstream+" "+r.Lang)
	return f.err
}
func (f *fake) Rollback(string, core.Mode) error { f.calls = append(f.calls, "rollback"); return f.err }
func (f *fake) Uninstall(_ string, _ core.Mode, s bool) error {
	f.calls = append(f.calls, map[bool]string{true: "uninstall+saves", false: "uninstall"}[s])
	return f.err
}

func sample() *fake {
	return &fake{list: []core.Status{
		{Upstream: "0.36.0", Mode: core.Tiles, HasData: true, RuRevision: 1},
		{Upstream: "0.35.0", Mode: core.Tiles, HasFull: true, HasData: true, RuRevision: 1},
		{Upstream: "0.35.0", Mode: core.Console, HasFull: true, RuRevision: 1},
	}}
}

func TestFlow(t *testing.T) {
	f := sample()
	m := New(f, nil)
	m.Refresh()
	m.Wait()
	v := m.Snapshot()
	if strings.Join(v.Versions, ",") != "0.36.0,0.35.0" || v.Selected != "0.36.0" {
		t.Fatalf("%+v", v)
	}
	if !v.CanInstall || v.CanPlay || !v.ForcedDataOnly {
		t.Fatalf("%+v", v)
	}
	m.Install()
	m.Wait()
	if v = m.Snapshot(); !v.CanPlay || v.CanInstall || !strings.Contains(v.Message, "только описания") {
		t.Fatalf("%+v", v)
	}
	m.SetLang("en")
	m.Play()
	m.Rollback()
	m.Wait()
	m.Uninstall(false)
	m.Wait()
	want := "install 0.36.0 tiles|launch 0.36.0 en|rollback|uninstall"
	if got := strings.Join(f.calls, "|"); got != want {
		t.Fatal(got)
	}
	m.SetMode(core.Console)
	if v = m.Snapshot(); v.CanInstall || v.Status != "Нет сборки для этого режима" {
		t.Fatalf("%+v", v)
	}
}

func TestErrorsAreShown(t *testing.T) {
	f := sample()
	f.err = errors.New("нет сети")
	m := New(f, nil)
	m.Refresh()
	m.Wait()
	if v := m.Snapshot(); !strings.Contains(v.Message, "нет сети") || len(v.Versions) != 2 || v.Busy {
		t.Fatalf("%+v", v)
	}
}

func TestBusyBlocksAndCancels(t *testing.T) {
	f := sample()
	m := New(f, nil)
	m.Refresh()
	m.Wait()
	f.block = make(chan struct{})
	m.Install()
	if v := m.Snapshot(); !v.Busy || v.CanInstall || v.CanPlay {
		t.Fatalf("%+v", v)
	}
	m.Rollback() // игнорируется
	m.Cancel()
	m.Wait()
	if v := m.Snapshot(); v.Busy || v.Message != "Отменено" || len(f.calls) != 1 {
		t.Fatalf("%+v %v", v, f.calls)
	}
}

func TestCLI(t *testing.T) {
	f := sample()
	run := func(args ...string) (string, error) {
		var out, errOut bytes.Buffer
		err := cli.Run(context.Background(), f, args, &out, &errOut)
		return out.String() + errOut.String(), err
	}
	if s, err := run("list"); err != nil || strings.Count(s, "\n") != 3 {
		t.Fatal(s, err)
	}
	if s, err := run("install", "0.36.0"); err != nil || !strings.Contains(s, "только описания") {
		t.Fatal(s, err)
	}
	for _, bad := range [][]string{{}, {"bogus"}, {"install"}, {"list", "x"}, {"launch", "0.35.0", "--data-only"}} {
		if _, err := run(bad...); !errors.Is(err, cli.ErrUsage) {
			t.Errorf("%v: %v", bad, err)
		}
	}
	if _, err := run("launch", "0.35.0", "--mode", "x"); err == nil {
		t.Error("режим x принят")
	}
}
