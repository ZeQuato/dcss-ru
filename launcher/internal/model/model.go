// SPDX-License-Identifier: GPL-2.0-or-later

// Package model это логика окна без Fyne: что выбрано, какие кнопки активны,
// что показать. Окно только рисует View и вызывает действия.
package model

import (
	"context"
	"errors"
	"fmt"
	"sync"

	"github.com/ZeQuato/dcss-ru/launcher/internal/cli"
	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
)

// View это снимок для отрисовки.
type View struct {
	Versions []string // без повторов, новые сверху
	Selected string
	Mode     core.Mode
	DataOnly bool
	Lang     string
	Status   string  // состояние выбранной копии
	Message  string  // последнее сообщение или ошибка
	Busy     bool    // идёт долгая операция
	Progress float64 // 0..1, -1 если размер неизвестен

	CanInstall, CanPlay, CanUpdate, CanRollback, CanUninstall bool
	// ForcedDataOnly: полной сборки нет, возможны только описания.
	ForcedDataOnly bool
}

// Model потокобезопасна. onChange вызывается после каждого изменения из
// произвольной горутины; окно само переходит в поток интерфейса.
type Model struct {
	core     core.Core
	onChange func(View)

	mu     sync.Mutex
	list   []core.Status
	v      View
	cancel context.CancelFunc
	wg     sync.WaitGroup
}

// New создаёт модель. onChange может быть nil.
func New(c core.Core, onChange func(View)) *Model {
	if onChange == nil {
		onChange = func(View) {}
	}
	return &Model{core: c, onChange: onChange, v: View{Mode: core.Tiles, Lang: "ru"}}
}

// Snapshot возвращает текущее состояние.
func (m *Model) Snapshot() View {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.view()
}

// Wait ждёт завершения фоновых операций (для тестов и выхода).
func (m *Model) Wait() { m.wg.Wait() }

func (m *Model) current() *core.Status {
	for i := range m.list {
		if m.list[i].Upstream == m.v.Selected && m.list[i].Mode == m.v.Mode {
			return &m.list[i]
		}
	}
	return nil
}

func (m *Model) view() View {
	v := m.v
	v.Versions = nil
	for _, s := range m.list {
		if n := len(v.Versions); n == 0 || v.Versions[n-1] != s.Upstream {
			v.Versions = append(v.Versions, s.Upstream)
		}
	}
	s := m.current()
	if s == nil {
		v.Status = "Нет сборки для этого режима"
		if len(m.list) == 0 {
			v.Status = "Список версий пуст"
		}
		return v
	}
	v.Status = cli.Describe(*s)
	v.ForcedDataOnly = !s.HasFull && s.HasData
	if v.Busy {
		return v
	}
	available := s.HasFull && !v.DataOnly || s.HasData
	v.CanInstall = available && s.Installed == nil
	v.CanPlay = s.Installed != nil
	v.CanUpdate = available && s.UpdateAvailable
	v.CanRollback = s.Previous != nil
	v.CanUninstall = s.Installed != nil
	return v
}

func (m *Model) update(f func()) {
	m.mu.Lock()
	f()
	v := m.view()
	m.mu.Unlock()
	m.onChange(v)
}

func (m *Model) setList(l []core.Status) {
	m.list = l
	for _, s := range l {
		if s.Upstream == m.v.Selected {
			return
		}
	}
	m.v.Selected = ""
	if len(l) > 0 {
		m.v.Selected = l[0].Upstream
	}
}

func (m *Model) Select(version string)  { m.update(func() { m.v.Selected = version }) }
func (m *Model) SetMode(mode core.Mode) { m.update(func() { m.v.Mode = mode }) }
func (m *Model) SetDataOnly(on bool)    { m.update(func() { m.v.DataOnly = on }) }
func (m *Model) SetLang(lang string)    { m.update(func() { m.v.Lang = lang }) }

// background запускает операцию, если другая не идёт.
func (m *Model) background(start string, f func(context.Context) (string, error)) {
	ctx, cancel := context.WithCancel(context.Background())
	started := false
	m.update(func() {
		if m.v.Busy {
			return
		}
		started = true
		m.cancel = cancel
		m.v.Busy, m.v.Progress, m.v.Message = true, -1, start
	})
	if !started {
		cancel()
		return
	}
	m.wg.Add(1)
	go func() {
		defer m.wg.Done()
		defer cancel()
		msg, err := f(ctx)
		if errors.Is(err, context.Canceled) {
			msg = "Отменено"
		} else if err != nil {
			msg = "Ошибка: " + err.Error()
		}
		l, listErr := m.core.List()
		m.update(func() {
			if listErr == nil {
				m.setList(l)
			}
			m.v.Busy, m.v.Message = false, msg
		})
	}()
}

// Cancel прерывает текущую операцию.
func (m *Model) Cancel() {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.cancel != nil {
		m.cancel()
	}
}

// Refresh обновляет список версий.
func (m *Model) Refresh() {
	m.background("Загрузка списка версий...", func(ctx context.Context) (string, error) {
		_, err := m.core.Refresh(ctx)
		return "", err
	})
}

// Install ставит выбранную версию; он же обновляет.
func (m *Model) Install() {
	v := m.Snapshot()
	r := core.InstallRequest{Upstream: v.Selected, Mode: v.Mode, DataOnly: v.DataOnly}
	m.background("Установка...", func(ctx context.Context) (string, error) {
		last := -1
		b, err := m.core.Install(ctx, r, func(stage string, done, total int64) {
			f, percent := -1.0, -1
			if total > 0 {
				f = float64(done) / float64(total)
				percent = int(100 * f)
			}
			if percent == last && percent >= 0 {
				return // не чаще раза на процент
			}
			last = percent
			m.update(func() { m.v.Message, m.v.Progress = stage+"...", f })
		})
		if err != nil {
			return "", err
		}
		if b.Kind == core.DataOnly && !r.DataOnly {
			return "Готово. Полной русской сборки пока нет: переведены только описания.", nil
		}
		return fmt.Sprintf("Версия %s установлена.", r.Upstream), nil
	})
}

// Play запускает игру.
func (m *Model) Play() {
	v := m.Snapshot()
	err := m.core.Launch(core.LaunchRequest{Upstream: v.Selected, Mode: v.Mode, Lang: v.Lang})
	m.update(func() {
		m.v.Message = "Игра запущена."
		if err != nil {
			m.v.Message = "Ошибка: " + err.Error()
		}
	})
}

// Rollback возвращает предыдущую копию.
func (m *Model) Rollback() {
	v := m.Snapshot()
	m.background("Откат...", func(context.Context) (string, error) {
		return "Возвращена предыдущая копия.", m.core.Rollback(v.Selected, v.Mode)
	})
}

// Uninstall удаляет копии; подтверждение спрашивает окно.
func (m *Model) Uninstall(removeSaves bool) {
	v := m.Snapshot()
	m.background("Удаление...", func(context.Context) (string, error) {
		return "Версия удалена.", m.core.Uninstall(v.Selected, v.Mode, removeSaves)
	})
}
