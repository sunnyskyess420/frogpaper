One switch that keeps every random pick festive.

**Christmas pack (🎄)**
- New checkbox under the sidebar's **Random** button. Ticked, the dice and all seven pickers — subject, setting, style, lighting, colour, mood, atmosphere — draw only from a curated holiday set, so a roll can no longer land on a cyber ninja in a neon alley.
- **43 subjects** — santa claus, reindeer, rudolph, snowman, gingerbread man, gingerbread house and village, christmas tree, wreath, holly, mistletoe, stocking by the fireplace, nutcracker, wooden toy soldier, elf toymaker, santa's sleigh and workshop, toy train under the tree, snow globe, candlelit advent wreath, ice skater on a frozen lake, carol singers, horse-drawn sleigh, christmas feast table, hot cocoa by the fire, snow angel, snowy owl in flight, cardinal bird in snow, plus the winter animals that were already there.
- **24 settings** — christmas market square, christmas market at dusk, log cabin interior at christmas, cozy living room with a fireplace, cozy attic with fairy lights, grand staircase decorated for christmas, ice rink in a town square, candlelit church interior, christmas tree farm, frost-covered window at dusk, rooftop under falling snow, snow-covered bridge over a frozen river, snowy castle courtyard and more.
- **13 styles** — vintage christmas card, storybook illustration, woodcut print, paper cut-out, stained glass, claymation, gouache, oil painting…
- **Lighting, mood, atmosphere** — fairy lights, fireplace glow, starlit snow, frosty window light; merry, magical, heartwarming, wonder; falling snow, drifting snowflakes, glittering frost, chimney smoke.
- **12 colour pairs** — crimson, deep green, rich emerald, hazy gold, frosted silver, warm orange, bold scarlet, deep blue, pastel rose, soft ivory, frosted white.

**Details**
- **Off by default, and it never switches itself on in December.** The tick is saved in `config.json` and restored on the next launch.
- **The startup wallpaper follows it** — with auto-generate on and a blank startup subject, the launch image draws a festive subject instead of reaching into the full bank.
- **Frog cameos are muted** while the pack is on: a frog in a snowman scene is exactly what the switch promises not to deliver.
- **Unticking restores the full lists immediately**, and a value already typed into a row is never rewritten.
- **The lists are plain data.** `christmas_pack.json` ships beside the other data files and can be edited; values the app has never seen are still offered while the pack is on.
- **A regression guard for invisible controls.** The first build put the switch inside the hidden Prompt Builder notebook — present, but impossible to click. `tests/test_app_smoke.py` now asserts the switch is actually on screen.

**Install:** `FrogPaper-Setup-1.12.0.exe`
