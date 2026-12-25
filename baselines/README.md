# baselines

`<url_id>.txt` — эталонный чистый текст основного контента страницы.

`token_overhead = token_count(returned_text) / token_count(baseline_text)`,
обе величины считаются tiktoken `o200k_base`.

Пока файлов нет: baseline нужно снять с эталонного рендера (или из
ручного/проверенного извлечения) и положить сюда ДО первого прогона.
`token_overhead` без baseline остаётся null.
