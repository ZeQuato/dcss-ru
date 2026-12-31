// SPDX-License-Identifier: GPL-2.0-or-later

// Package ui это окно на Fyne. Логики здесь нет, она в пакете model.
package ui

import (
	"fyne.io/fyne/v2"
	"fyne.io/fyne/v2/container"
	"fyne.io/fyne/v2/dialog"
	"fyne.io/fyne/v2/lang"
	"fyne.io/fyne/v2/widget"

	"github.com/ZeQuato/dcss-ru/launcher/internal/core"
	"github.com/ZeQuato/dcss-ru/launcher/internal/model"
)

const (
	labelTiles   = "Графика (tiles)"
	labelConsole = "Терминал (console)"
	labelRu      = "Русский"
	labelEn      = "English"
)

// Window это главное окно.
type Window struct {
	Win   fyne.Window
	Model *model.Model

	versions *widget.Select
	mode     *widget.RadioGroup
	lang     *widget.RadioGroup
	dataOnly *widget.Check
	status   *widget.Label
	message  *widget.Label
	bar      *widget.ProgressBar
	spinner  *widget.ProgressBarInfinite

	install, play, update, rollback, remove, refresh, cancel *widget.Button
}

// New строит окно. Первую загрузку списка запускает вызывающий.
func registerFyneRU() {
	_ = lang.AddTranslationsForLocale([]byte(`{
		"(Select one)": "(Выбери)",
		"OK": "ОК",
		"Cancel": "Отмена",
		"Close": "Закрыть",
		"Error": "Ошибка",
		"Quit": "Выход",
		"Select": "Выбрать"
	}`), fyne.Locale("ru"))
}

func New(app fyne.App, c core.Core) *Window {
	registerFyneRU()
	w := &Window{Win: app.NewWindow("DCSS по-русски")}
	w.Model = model.New(c, func(v model.View) { fyne.Do(func() { w.render(v) }) })
	m := w.Model

	w.versions = widget.NewSelect(nil, nil)
	w.versions.PlaceHolder = "Версия"
	w.mode = widget.NewRadioGroup([]string{labelTiles, labelConsole}, nil)
	w.lang = widget.NewRadioGroup([]string{labelRu, labelEn}, nil)
	w.mode.Horizontal, w.mode.Required = true, true
	w.lang.Horizontal, w.lang.Required = true, true
	w.dataOnly = widget.NewCheck("Только описания (официальная сборка)", nil)
	w.status, w.message = widget.NewLabel(""), widget.NewLabel("")
	w.message.Wrapping = fyne.TextWrapWord
	w.bar, w.spinner = widget.NewProgressBar(), widget.NewProgressBarInfinite()

	w.install = widget.NewButton("Установить", m.Install)
	w.play = widget.NewButton("Играть", m.Play)
	w.play.Importance = widget.HighImportance
	w.update = widget.NewButton("Обновить", m.Install)
	w.rollback = widget.NewButton("Откатить", m.Rollback)
	w.remove = widget.NewButton("Удалить", w.confirmRemove)
	w.refresh = widget.NewButton("Проверить версии", m.Refresh)
	w.cancel = widget.NewButton("Отмена", m.Cancel)

	w.Win.SetContent(container.NewPadded(container.NewVBox(
		widget.NewForm(
			widget.NewFormItem("Версия", w.versions),
			widget.NewFormItem("Режим", w.mode),
			widget.NewFormItem("Язык игры", w.lang),
		),
		w.dataOnly,
		w.status,
		container.NewGridWithColumns(5, w.play, w.install, w.update, w.rollback, w.remove),
		container.NewGridWithColumns(2, w.refresh, w.cancel),
		w.bar, w.spinner, w.message,
	)))
	w.Win.Resize(fyne.NewSize(680, 380))
	w.render(m.Snapshot())
	w.bind()
	return w
}

// bind ставит обработчики после первой отрисовки.
func (w *Window) bind() {
	m := w.Model
	w.versions.OnChanged = m.Select
	w.mode.OnChanged = func(s string) {
		if s == labelConsole {
			m.SetMode(core.Console)
		} else {
			m.SetMode(core.Tiles)
		}
	}
	w.lang.OnChanged = func(s string) {
		if s == labelEn {
			m.SetLang("en")
		} else {
			m.SetLang("ru")
		}
	}
	w.dataOnly.OnChanged = m.SetDataOnly
}

func enable(d fyne.Disableable, on bool) {
	if on {
		d.Enable()
	} else {
		d.Disable()
	}
}

func show(o fyne.CanvasObject, on bool) {
	if on {
		o.Show()
	} else {
		o.Hide()
	}
}

// render вызывается только в потоке интерфейса. Поля меняются напрямую, а не
// через SetSelected: тот вызвал бы OnChanged и зациклил обновление.
func (w *Window) render(v model.View) {
	w.versions.Options, w.versions.Selected = v.Versions, v.Selected
	w.versions.Refresh()
	w.mode.Selected = map[core.Mode]string{core.Tiles: labelTiles, core.Console: labelConsole}[v.Mode]
	w.mode.Refresh()
	w.lang.Selected = map[string]string{"ru": labelRu, "en": labelEn}[v.Lang]
	w.lang.Refresh()
	w.dataOnly.Checked = v.DataOnly || v.ForcedDataOnly
	w.dataOnly.Refresh()

	w.status.SetText("Состояние: " + v.Status)
	w.message.SetText(v.Message)
	enable(w.versions, !v.Busy)
	enable(w.mode, !v.Busy)
	enable(w.dataOnly, !v.Busy && !v.ForcedDataOnly)
	enable(w.install, v.CanInstall)
	enable(w.play, v.CanPlay)
	enable(w.update, v.CanUpdate)
	enable(w.rollback, v.CanRollback)
	enable(w.remove, v.CanUninstall)
	enable(w.refresh, !v.Busy)
	enable(w.cancel, v.Busy)
	show(w.bar, v.Busy && v.Progress >= 0)
	show(w.spinner, v.Busy && v.Progress < 0)
	if v.Progress >= 0 {
		w.bar.SetValue(v.Progress)
	}
}

func (w *Window) confirmRemove() {
	saves := widget.NewCheck("Удалить и сохранения этой версии", nil)
	dialog.ShowCustomConfirm("Удалить версию?", "Удалить", "Оставить",
		container.NewVBox(widget.NewLabel("Официальная установка не затрагивается."), saves),
		func(ok bool) {
			if ok {
				w.Model.Uninstall(saves.Checked)
			}
		}, w.Win)
}
