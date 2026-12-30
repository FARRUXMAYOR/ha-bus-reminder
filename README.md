# Bus Reminder

Home Assistant integration: live arrival times on a card, and a reminder with voice on any device connected to Home Assistant.
Works in every city whose stops show arrival times in Yandex Maps. Languages: English, Русский, Oʻzbekcha.

## Install
1. HACS → ⋮ → Custom repositories → add `https://github.com/FARRUXMAYOR/ha-bus-reminder` (type: Integration) → install **Bus Reminder**. Or copy `custom_components/bus_reminder` to the `custom_components` folder by hand. Restart Home Assistant.
2. Settings → Devices & services → Add integration → **Bus Reminder**. Paste the link to your stop (Yandex Maps → stop → Share), choose the lines.
3. Refresh the page (F5) on every device that should show reminders.
4. **Add reminder**: line, days, time, minutes before arrival, devices.
5. Dashboard → Add card → **Bus Reminder**. The card finds the stops by itself.

## Devices
| Device | What happens |
|---|---|
| Browser, tablet, wall panel with Home Assistant open | window with two buttons + voice |
| Android phone with the app | notification with two buttons + voice, also when the app is closed |
| iPhone with the app | notification with two buttons + sound (iOS does not let it speak) |
| Speaker (`media_player`) | voice only |

* "Got it" stops the reminder for today only on the device where it was pressed (and on speakers). "Wait for the next" announces the next vehicle.
* A device gets its own name in the card editor, opened on that device.
* A browser allows sound only after the page was touched once; until then the window shows "Tap the screen to enable sound".
* *Tablet display*: an entity that turns the display on (Fully Kiosk, a button, …). *Phone, if the screen is not open*: spare device.
* For your own automations use the reminder's event entity: `announced`, `dismissed`, `wait_next`, `no_answer`.

## Good to know
Data comes from the public Yandex Maps stop page, this is not an official API and it may change. This project is not affiliated with Yandex. The [Yandex Maps terms](https://yandex.com/legal/maps_termsofuse/) allow personal, non-commercial use of the data only, so please use the integration that way. The voice is made by Microsoft Edge TTS (the text contains only the line and the destination); without it a built-in generic voice is used.

---
**Русский.** Скопируйте папку в `custom_components`, перезапустите Home Assistant, добавьте интеграцию «Bus Reminder», вставьте ссылку на остановку из Яндекс Карт, выберите маршруты, обновите страницу на устройствах и добавьте напоминание.

**Oʻzbekcha.** Papkani `custom_components` ichiga koʻchiring, Home Assistant'ni qayta yoqing, «Bus Reminder» integratsiyasini qoʻshing, Yandex Xaritalardagi bekat havolasini qoʻying, avtobuslarni tanlang, qurilmalarda sahifani yangilang va eslatma qoʻshing. Home Assistant'ning oʻzida oʻzbek tili yoʻq, shuning uchun sozlash oynalari inglizcha yoki ruscha; karta, eslatma va ovoz oʻzbekcha.
