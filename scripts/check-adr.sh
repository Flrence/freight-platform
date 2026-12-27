#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob
files=(docs/adr/[0-9]*.md)
(( ${#files[@]} >= 5 )) || { echo 'Меньше пяти ADR'; exit 1; }
for file in "${files[@]}"; do
  for section in '## Контекст' '## Движущие факторы' '## Рассмотренные варианты' '## Решение' '## Последствия'; do
    grep -Fxq "$section" "$file" || { echo "$file: нет $section"; exit 1; }
  done
  for marker in 'Что пересмотрит решение' 'Отрицательные' 'Определяющий довод' '**Статус**' '**Дата**' '**Участники**'; do
    grep -Fq "$marker" "$file" || { echo "$file: нет $marker"; exit 1; }
  done
  grep -Fq "$(basename "$file")" docs/adr/README.md || { echo "$file: нет в указателе"; exit 1; }
  awk '/^## Движущие факторы/{f=1;next} /^## /{f=0} f' "$file" | grep -E '`(FR|NFR|BR|C)-[A-Z0-9-]+`' >/dev/null
  n=$(awk '/^## Рассмотренные варианты/{f=1;next} /^## /{f=0} f && /^\|/{n++} END{print n+0}' "$file")
  (( n >= 4 )) || { echo "$file: меньше двух вариантов"; exit 1; }
done
echo 'ADR checks passed'
