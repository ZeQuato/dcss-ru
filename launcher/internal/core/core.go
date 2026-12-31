// SPDX-License-Identifier: GPL-2.0-or-later

package core

import (
	"context"
	"errors"
)

// Kind это способ русификации установленной копии.
type Kind string

const (
	// Full это полная русская сборка.
	Full Kind = "full"
	// DataOnly это официальный пакет с русскими описаниями.
	DataOnly Kind = "data"
)

// Build это установленная копия.
type Build struct {
	ID         string `json:"id"` // имя каталога: "ru1" или "data1"
	Kind       Kind   `json:"kind"`
	RuRevision int    `json:"ru_revision"`
	Binary     string `json:"binary"` // путь внутри каталога копии, через "/"
}

// Status это состояние пары "версия, режим" для списка в окне.
type Status struct {
	Upstream  string
	Mode      Mode
	Installed *Build // nil, если не установлена
	Previous  *Build // куда откатит Rollback, nil если некуда
	// Доступно в манифесте для этой платформы.
	HasFull, HasData bool
	RuRevision       int
	UpdateAvailable  bool
}

// Progress сообщает этап и байты; total = 0, если размер неизвестен.
// Вызывается из рабочей горутины.
type Progress func(stage string, done, total int64)

// InstallRequest описывает установку. DataOnly просит режим "только описания"
// явно; если полной сборки нет, он выбирается сам.
type InstallRequest struct {
	Upstream string
	Mode     Mode
	DataOnly bool
}

// LaunchRequest описывает запуск. Lang: "ru" или "en", пусто значит "ru".
type LaunchRequest struct {
	Upstream string
	Mode     Mode
	Lang     string
}

// Core это граница между ядром и интерфейсами (окно, командная строка).
// Методы безопасны для вызова из разных горутин; операции записи идут по одной.
type Core interface {
	// Refresh скачивает манифест. Без сети берётся сохранённая копия, а
	// ошибка сети возвращается вместе со списком.
	Refresh(ctx context.Context) ([]Status, error)
	// List отдаёт состояние без сети.
	List() ([]Status, error)
	// Install ставит или обновляет копию и возвращает то, что поставлено.
	Install(ctx context.Context, r InstallRequest, p Progress) (*Build, error)
	// Launch запускает игру и не ждёт её завершения.
	Launch(r LaunchRequest) error
	// Rollback меняет местами текущую и предыдущую копии.
	Rollback(upstream string, m Mode) error
	// Uninstall удаляет копии. Сохранения удаляются только при removeSaves.
	Uninstall(upstream string, m Mode, removeSaves bool) error
}

// Ошибки, которые интерфейс показывает особо.
var (
	ErrNotInstalled = errors.New("эта версия не установлена")
	ErrNoPrevious   = errors.New("нет предыдущей копии для отката")
	ErrUnavailable  = errors.New("для этой версии и платформы нет подходящей сборки")
	ErrChecksum     = errors.New("контрольная сумма не совпала, файл отвергнут")
	ErrNoManifest   = errors.New("список версий ещё не загружен")
)
