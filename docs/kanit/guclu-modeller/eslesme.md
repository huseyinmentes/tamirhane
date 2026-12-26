# Her gizli test, raporun hangi cümlesine dayanıyor

Koşulardan önce yazıldı. Amaç: ajandan istenen her şeyin raporda bir karşılığı olsun; raporda bulunmayan bir beklenti yüzünden kimse "yanlış" sayılmasın. Ad, testin sonundaki kısımdır; raporlar `rapor/` klasöründe.

## sqlglot-20b1a60c

| Test | Raporun dayanağı |
|---|---|
| `test_qualify_columns` | Örnek; "An entry that is only a name … keep referring to the output column" |
| `test_qualify_order_by_source_columns` | "must mean what the original means in its own database"; `DISTINCT ON`; diğer lehçeler değişmez |
| `test_qualify_order_by_ambiguous_alias` | "has to raise `OptimizeError` with the text `Ambiguous column: email`" |
| `test_qualify_order_by_using_column` | "A column merged by `JOIN ... USING` is one input column" |
| `test_qualify_order_by_using_column_collision` | "PostgreSQL calls it ambiguous too; DuckDB takes the merged column" |
| `test_qualify_duckdb_collated_alias` | "whatever form the entry has"; "a name, also in parentheses" |
| `test_qualify_order_by_alias_fallback` | "An alias is also used inside an expression in DuckDB when no input column has that name" |
| `test_qualify_order_by_alias_in_subquery` | "A subquery inside such an expression is a query of its own" |

## sqlglot-a4c3e5e5

| Test | Raporun dayanağı |
|---|---|
| `test_date_timestamp_comparison` | "every kind of comparison SQL offers for two values or for a range, for either side", "a cast to a timestamp type around it", "Fractions of a second count at every step"; son cümle: `t.d = t.ts` aynen kalır |

## sqlglot-d5604439

| Test | Raporun dayanağı |
|---|---|
| `test_pseudocolumns` | Örnek; madde 1 |
| `test_ora_rowscn_source` | Madde 2: gerçek sütun önce gelir, alt sorgu onu taşımaz, belirsizlik hatadır |
| `test_merge_ora_rowscn` | Madde 2: "must not lose which table is meant when it merges subqueries, renames aliases" |
| `test_user_and_uid` | Madde 3 |

## sqlglot-447a8a89

| Test | Raporun dayanağı |
|---|---|
| `test_qualify_columns` | Örnek; `ON`, `LATERAL`, `FROM` görünürlük kuralları; "the name has to stay as it is written"; DuckDB değişmez |

## sqlglot-d0f0023c

| Test | Raporun dayanağı |
|---|---|
| `test_dune` | "Bytes from any dialect are written for Postgres as `DECODE(...)`" |
| `test_hexadecimal_literal` (MySQL) | Aynı cümle; "an odd number of digits gets a leading zero" |
| `test_hex_md5_digest` (Postgres) | "the lowercase hex text of an MD5 digest is just `MD5(...)`" ve büyük harfli hâli |
| `test_hex_literals` (Postgres) | `x'00F'` olduğu gibi, tür `BIT`; Trino'da `BINARY`; `0xFF`, `0x_FF` onluk |
| `test_hex_literal_whitespace` (Trino) | Son paragraf (Unicode `White_Space`, `TokenError`) |

## sqlglot-d4bc0349

| Test | Raporun dayanağı |
|---|---|
| `test_empty_group_by` | Bölüm 1 |
| `test_empty_group_by_min_max` | "some functions which aggregate in one form do not in another", "a window can matter as well, also a named one" |
| `test_qualify_columns` | Bölüm 2: örnek, sürüm 2.0.0, `a + 1` |
| `test_group_by_all_having_with_unexpanded_star` | "a star that was not expanded … has to stay as it is written" |

## svelte-d404d7ac

| Test | Raporun dayanağı |
|---|---|
| `keeps running nested $effect.root …` | Örnek; "Several roots created by the same effect, and effects deeper inside such a root" |
| `error in one root …`, `error in a later root …` (iki test), `error after scheduling …` | "Errors" maddesi |
| `re-entrant flushSync during traversal …`, `re-entrant flushSync detaching a root …` | "`flushSync` inside an effect" maddesi |
| `async-await-offscreen-binding` | "Branches that are not in the document yet" maddesi |
| `effect-root-detached-same-flush` | "a root that is created while the template reads a value, or while an `{#if ...}` condition is evaluated" |

## svelte-2a6fd9a1

| Test | Raporun dayanağı |
|---|---|
| `async-derived-function-blocker`, `async-derived-blocker-alias` | Örnek ve "Reading the same thing through a derived should make no difference" |
| `…-function-blocker-after-await` | "before or after the first `await` of the script" |
| `…-function-blocker-chain` | "functions …, other deriveds, `$derived.by`" |
| `…-function-blocker-multiple`, `…-blocker-forward-arrow` | "How the declarations are written must not matter"; "also ones declared further down" |
| `…-blocker-default` | "destructured deriveds with default values" |
| `…-blocker-store` | "store subscriptions (`$store`)" |
| `async-derived-independent-props` | Son bölümdeki örnek |

## svelte-cd79d1d9

| Test | Raporun dayanağı |
|---|---|
| `state-pattern-object` | Örnek |
| `state-pattern-order` | "An assignment is an expression whose value is the right-hand side"; üreteç cümlesi |
| `state-pattern-assignment` | "In assignments to state, deriveds and stores", "async functions with an `await` inside the pattern" |
| `async-state-pattern` | "also when the value itself or a default inside the pattern contains an `await`" |
| `state-pattern-blocks` | `{#each}` ve `{#snippet}` maddesi; `$rows[0].item.count++` cümlesi |
| `each-block-destructured-default-binding` | "In components without runes, a name from such a pattern can still be bound" |

## svelte-6342deb8

| Test | Raporun dayanağı |
|---|---|
| `async-for-await` | Örnek; döngüye ait her şey; "also when the loop ended through an error that was caught" |
| `async-for-await-iterator` | "the methods of the iterator …, the `finally` of a generator, the `then` of a value" |
| `async-for-await-targets` | "The loop variable can be anything the language allows" |
| `async-for-await-const` | "`constant_assignment`, \"Cannot assign to constant\"" |
| `clears context before each implicit for-await suspension` | "the context must not leak" paragrafı |

## svelte-c47729b8

| Test | Raporun dayanağı |
|---|---|
| `reactivity-refused-write` | Üç maddenin tamamı: hiç değişmez; içeriğe bağlı değildir; içeride oluşturulan nesne serbesttir |

## svelte-71a75967

| Test | Raporun dayanağı |
|---|---|
| `svelte-meta-component` | Örnek tablo; "Every element has to carry the location where it is written" |
| `svelte-meta-component-async` | "whether one of these parts finishes later because it contains an `await`" |
| `svelte-meta-html-snippet` | İlk madde |
| `svelte-meta-raw-snippet` | İkinci madde |
| `svelte-meta-native-slot` | Üçüncü madde |
