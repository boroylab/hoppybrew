# Bottling: what HoppyBrew warns about, and why

Beer goes on making carbon dioxide (CO2) in the bottle for as long as the yeast
finds sugar. Too much of it bursts glass. HoppyBrew warns, explains, and asks a
second time when a figure is dangerous. It never refuses, and it never says that a
bottle is safe: it cannot see the glass.

The sentences and the limits are in `services/backend/modules/packaging_checks.py`,
in one place, so that the fermentation page, the packaging sheet and the
conditioning page say the same.

## Has it finished?

| What the readings say | What HoppyBrew says |
| --- | --- |
| Falling by 0.002 or more over the last days | Still working |
| More than 0.003 above the FG expected, and no two equal readings | Not finished yet |
| More than 0.003 above it, and standing still | Stopped too high |
| At the FG expected, but no two equal readings two days apart | Measure again, and from which day |
| At the FG expected, and two equal readings | It can be bottled |
| Standing still, and no FG to compare with | It cannot be judged |

Two equal readings show that the yeast has stopped, not that the sugar is gone. A
beer that stands still at 1.020 when 1.010 was expected can start again in the
bottle, for instance because it stands warmer there or because bottling stirred
the yeast up. That is why equal readings never take this warning away.

A high final gravity can be right: after a warm mash, with a yeast that leaves a
lot of sugar, or without alcohol. The brewer can say so once. It is kept as a note
on the batch's timeline and can be taken back. Milk sugar is part of the forecast
already. A cider is different: all of its sugar ferments, so there the Stabilise
step says it.

## How much CO2 could still come

By the alcohol the rest would make, with the formula HoppyBrew uses for ABV
everywhere, and one CO2 for every alcohol:

    volumes = gravity points x 131.25 x 10 x 0.789 x (44.01 / 46.07) / 1.96

From 1.020 to 1.010 that is 1.31 % alcohol, 9.9 g of CO2 in a litre, or 5.0
volumes. The rule of thumb of two gravity points for one volume says the same [3],
and the Brewers Association counts about 2.5 volumes for each degree Plato [1]. The
yeast may stop earlier, so the figure is written as "up to".

It is added to what the sugar gives: 2.5 volumes from the priming sugar and 5.0
from the beer are 7.5 in the bottle.

## What bottles are made for

| Volumes of CO2 | What HoppyBrew does |
| --- | --- |
| up to 3.0 | nothing |
| 3.0 to 3.5 | asks for strong bottles |
| above 3.5 | warns, and asks a second time |
| above 4.0 | says that even strong beer bottles are made for less |

Two bottling guides give the same limits: 3 volumes for thin 12 oz bottles, 3.5 for
half-litre European and 33 cl Belgian ones, 4 for swing-top bottles and 7 for
champagne bottles [2, 4]. They are guides for sound glass. Glass makers do not print
a limit on a bottle; they ask that the bottle is chosen for its contents, warn that
the pressure climbs steeply with the temperature, and advise against using
pressurised bottles again, because scratches weaken them [5]. The Brewers
Association gives no single limit either: ask whoever makes the bottle [1].

## What to do about a beer that stopped too high

Check the figure, warm the beer by a few degrees, stir the yeast up gently, wait and
measure again. This is what brewing magazines advise for a slow or stopped
fermentation [6].

## Sources

Read on 29 December 2026.

1. Brewers Association, *Preventing Package Over-Pressurization* (best practice
   guidance): <https://cdn.brewersassociation.org/wp-content/uploads/2020/01/Preventing-Package-Over-Pressurization.pdf>
2. Northern Brewer, *Advanced Bottle Conditioning*:
   <https://cdn.homebrewtalk.com/data/attach/116/116240-AdvancedBottleConditioning.pdf>
3. Craft Beer & Brewing, *Better Bottling*: <https://beerandbrewing.com/better-bottling/>
4. Llanblethian Orchards, *Bottle Conditioned Cider Guide*:
   <https://llancider.wales/wp-content/uploads/2018/09/Bottle-Conditioning-guide.pdf>
5. Verallia, *Good practices for the use of Verallia bottles for carbonated products*
   (2015): <https://es.verallia.com/sfsites/c/sfc/servlet.shepherd/document/download/0692o00000NXIMSAA5>
6. Brew Your Own, *Getting a Stalled Fermentation Back on Track*:
   <https://byo.com/articles/getting-a-stalled-fermentation-back-on-track/>
