// SPDX-License-Identifier: GPL-2.0-or-later
// Мини-каркас тестов: без внешних библиотек, C++11.
#pragma once

#include <iostream>
#include <string>

static int g_checks = 0, g_failures = 0;

template <typename A, typename B>
static void check_eq(const A& got, const B& want, const char* file, int line,
                     const std::string& what)
{
    ++g_checks;
    if (got == want)
        return;
    ++g_failures;
    std::cerr << file << ":" << line << ": " << what << "\n  получено:  "
              << got << "\n  ожидалось: " << want << "\n";
}

#define CHECK_EQ(got, want) \
    check_eq((got), (want), __FILE__, __LINE__, #got)
#define CHECK_CASE(got, want, name) \
    check_eq((got), (want), __FILE__, __LINE__, (name))
#define CHECK(cond) check_eq(bool(cond), true, __FILE__, __LINE__, #cond)

static int report(const char* suite)
{
    std::cout << suite << ": " << g_checks << " проверок, ошибок "
              << g_failures << "\n";
    return g_failures ? 1 : 0;
}
