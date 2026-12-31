# Отдельная сборка движка и тестов, без crawl. Запуск: make -C engine test
CXX ?= g++
CXXFLAGS ?= -O1 -g -Wall -Wextra -Werror
override CXXFLAGS += -std=c++11 -pedantic
BUILD ?= build

# ru_hooks.cc зависит от crawl и здесь не собирается.
SRC = ru_text.cc ru_catalog.cc ru_grammar.cc ru_items.cc ru_l10n.cc
OBJ = $(SRC:%.cc=$(BUILD)/%.o)

test: $(BUILD)/test_units $(BUILD)/test_phrases
	cd $(BUILD) && ./test_units
	$(BUILD)/test_phrases ../translations/ru/strings tests/fixtures/phrases.tsv

$(BUILD)/%.o: %.cc $(wildcard *.h)
	@mkdir -p $(BUILD)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(BUILD)/test_%: tests/test_%.cc tests/check.h $(OBJ)
	$(CXX) $(CXXFLAGS) $< $(OBJ) -o $@

clean:
	rm -rf $(BUILD)

.PHONY: test clean
.SECONDARY:
