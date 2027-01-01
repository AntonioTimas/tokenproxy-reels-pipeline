# TokenProxy Reels / Shorts Pipeline (Python + n8n)

Готовый open-source конвейер пакетной генерации вертикальных видео **9:16** (Reels / Shorts / TikTok) по единому API в рублях без VPN:

1. **Сценарий (JSON)** — `deepseek/deepseek-v4-flash` (~0,05 ₽)
2. **3 стартовых кадра 9:16** — `google/nano-banana-3` (2,07 ₽/фото)
3. **3 видеосцены Image-to-Video по 8 сек** — `google/veo-3.1-lite` (4,31 ₽/сек) или эконом-режим `google/veo-3.1-lite-relaxed` (2,16 ₽/сек)
4. **Озвучка диктора (MP3)** — `elevenlabs/multilingual-v2` (13,23 ₽/мин) или `openai/gpt-4o-mini-tts` (2,53 ₽/мин)
5. **Финальная склейка** — локальный `ffmpeg` в готовый `final_reel.mp4`

Работает на стандартной библиотеке Python 3.11+ (`urllib`, без `pip install`) через единый API-ключ **[TokenProxy](https://tokenproxy.ru)** с оплатой в рублях (СБП / карты РФ / УПД) и автовозвратом **0 ₽** при сбое или модерации.

---

## Себестоимость 1 ролика (24 секунды, 3 сцены)

| Режим | Связка моделей | Итого за 1 ролик | 100 роликов |
|---|---|---:|---:|
| **Эконом** | `veo-3.1-lite-relaxed` + `nano-banana-3` + `gpt-4o-mini-tts` | **~59 ₽** | ~5 900 ₽ |
| **Быстрый продакшн** | `veo-3.1-lite` + `nano-banana-3` + `elevenlabs/multilingual-v2` | **~115 ₽** | ~11 500 ₽ |

Посчитать свой объём и сравнить с Kling 4.0 / Seedance 2.5 / Suno v5: [Калькулятор цен TokenProxy →](https://tokenproxy.ru/calculators/token-price)

---

## Быстрый старт (за 60 секунд)

1. Получите API-ключ в личном кабинете [tokenproxy.ru](https://tokenproxy.ru) (пополнение от 100 ₽ по СБП).
2. Убедитесь, что установлен `ffmpeg` (`brew install ffmpeg` на macOS или `apt install ffmpeg` на Ubuntu).
3. Запустите пайплайн:

```bash
export TOKENPROXY_API_KEY="tp_live_ваш_ключ"

# Быстрый продакшн (~115 ₽ за 24 сек с ElevenLabs)
python3 pipeline.py --topic "Как бариста варит идеальный утренний эспрессо"

# Эконом-режим (~59 ₽ за 24 сек на veo-3.1-lite-relaxed + gpt-4o-mini-tts)
python3 pipeline.py \
  --topic "5 ошибок при выборе кофемашины домой" \
  --video-model google/veo-3.1-lite-relaxed \
  --tts-model openai/gpt-4o-mini-tts \
  --voice alloy
```

Готовый файл сохранится в `./output/final_reel.mp4` вместе со всеми промежуточными кадрами, клипами и MP3-озвучкой.

---

## Поддержка `n8n`

В файле [`n8n-reels-workflow.json`](./n8n-reels-workflow.json) лежит готовый шаблон воркфлоу для `n8n`:
- Импортируйте JSON через **Workflows → Import from File**.
- Задайте переменную `TOKENPROXY_API_KEY` в настройках credentials (`Header Auth`: `Authorization: Bearer tp_live_...`).
- Запускайте генерацию по вебхуку или расписанию.

---

## Полезные ссылки и документация

- [TokenProxy — единый AI API в рублях без VPN](https://tokenproxy.ru)
- [Документация Async Media API](https://tokenproxy.ru/docs/media-api)
- [Google Veo 3.1 API в РФ](https://tokenproxy.ru/veo-api)
- [ElevenLabs API (`/v1/audio/speech`) в рублях](https://tokenproxy.ru/elevenlabs-api)
- [Калькулятор стоимости AI API в ₽](https://tokenproxy.ru/calculators/token-price)

## License

MIT
