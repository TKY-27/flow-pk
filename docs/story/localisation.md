# Localisation: Japanese, Simplified Chinese, Traditional Chinese (Taiwan)

Speech is English only. Every line carries four subtitle texts in `docs/story/lines/*.txt` (`en`, `ja`, `cn`, `tw`), written
from the scene and the speaker, not from the English words. World texts are in `src/game/story/world.json`.

## Rules, checked by `pipeline/voice/lines.py`

| | en | ja | zh-Hans | zh-Hant |
|---|---|---|---|---|
| Row width, full-width units | 42 half | 16 (13 is the aim) | 16 | 16 |
| Rows per subtitle | 2 | 2 | 2 | 2 |
| Punctuation | full | no 。、 / half-width space / ？！ | no ，。 / space / ？！ | ， inside a row, nothing at the end, ？！ |
| Reading speed used for hold time | 20/s | 7/s | 9/s | 9/s |

- Every language has the same number of subtitles per line, so one set of times serves all four. Breaks fall at a sense
  boundary in each language, not where the English breaks.
- A subtitle outstays its audio when it needs to: the build holds it for the slowest language, up to the next one.
- Japanese and Chinese follow the Netflix guides for punctuation, two-row limit and voices heard through a device. Row width is
  16 for Japanese, wider than the guide's 13 for translation, because the lines are short and the player's eyes are busy; most
  rows are under 13. Fast barks exceed 4 characters per second in Japanese. That is a real compromise; hold time carries it.

## Voices

| | Japanese | Simplified Chinese | Traditional Chinese |
|---|---|---|---|
| Handler | plain form, noun endings, 私, no feminine particles | dropped subjects, no 吧/呢 | same, Taiwan building words: 頂樓, 鷹架, 水電工 |
| Pilot | 俺, 〜さ, 〜な; calls the runner お客さん | 咱俩, 这位乘客, softeners | 這位乘客, 我們倆 |
| Controller | full keigo, お〜ください, never a plain form | 您, 请, notice-board register | 您, 請, 同仁, 到府 |
| Dispatcher, units | noun stops, 〜中 | 四-character reports | 全員, 回報 |
| Wardens | 1: 〜ぞ, 頼む; 2: orders; 3: slips into です when frightened | 1: 算我求你; 3: repeats | 1: 拜託; 3: repeats |

The runner's gender is a player choice, so no line gives it: "them" in English, no pronoun in Japanese, 人 or 那位 instead of 他
in Chinese. The controller's 檔案科的那位同仁 keeps the courtesy.

## Terms

| English | ja | zh-Hans | zh-Hant |
|---|---|---|---|
| Interior Directorate | 内務局 | 内政总署 | 內政總署 |
| the Census | 国勢調査 | 普查 | 普查 |
| Warden | 巡視官 | 巡查员 | 巡查員 |
| roof team (Interceptors) | 屋上班 | 屋顶小组 | 屋頂小組 |
| Kestrel | ケストレル | 红隼 | 紅隼 |
| setfoam | 硬化フォーム | 速凝泡沫 | 速凝泡沫 |
| tether | テザー | 电击索 | 電擊索 |
| Gaivota (call sign) | ガイヴォタ | 海鸥号 | 海鷗號 |
| mole | 防波堤 | 防波堤 | 防波堤 |
| pilot station | 水先案内所 | 引航站 | 引水站 |
| plant (roof machinery) | 機械 | 设备 | 設備 |
| film | フィルム | 胶片 | 膠片 |

"Souls on board" is not used. The question is an ordinary clerk's question in all four languages, and the answer is a number.

## Back-translation pass, 2026-12-22

Each language was read on its own with the English hidden, turned back into English and compared. Done by the same model that
wrote the translations, so it catches drift, not taste. **No native speaker has reviewed these texts.**

| Line | Read back as | Fixed to |
|---|---|---|
| ja intro.03 | "a part was burned" (一部 is "a copy" or "a part") | もう１つの写しは |
| ja intro.10 | "a drawer was left open" (nobody did it) | 引き出しを お閉め忘れです: you forgot |
| ja, zh extraction.01 | zh: "I caught you", a captor's line | 接到你了; ja つかんだ |
| ja hard_landing.b | "then leave there"; the repeated "stand" was gone | なら 別の場所で立て |
| ja he_found_us | "the line was found, your place not yet" | 見つかったのは回線だ お前じゃない |
| ja time_low.a | "that bastard is burning fuel" (奴 for the pilot) | パイロットは |
| ja pa_runner.b | "there are vacant seats" | 席はまだ残してございます 退職届は誰も書いておりません |
| ja waiting.e | a threat to leave; the regret was gone | 悪いが 本当に出る |
| ja colleague_down.w1a | lost the repetition that shows he has forgotten the chase | ここにいる ここにいるぞ |
| zh intro.05 | "press twice when you hear me" | 明白就按两下: yes |
| zh first_sighting.a | "do not give them stairs", as an object | 别让他们用上楼梯 |
| zh talk.a | "a film we have not used up... it is nothing special" | 还没处理完, 不过就是这么一件事 |
| zh waiting.b | "continue", like a button | 别停 |
| zh tether | "releasing electric cable" | 电击索 |
| zh "plant" | 机组 can be read as an air crew | 设备 |
| zh-Hant first_sighting.c | 曝光: "you have been publicised" | 他們看到了 |
| zh-Hant gap.i2a | 文書 reads as "a document" | 這個是檔案科的？ |
| zh "passenger" | 乘客 alone is a category, not a nickname | 这位乘客 / 這位乘客 |
