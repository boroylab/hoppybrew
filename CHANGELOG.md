# Changelog

All notable changes to HoppyBrew will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Numbers in parentheses, such as (#771), refer to HoppyBrew's earlier
development history. They are kept as a record and do not link to issues or
pull requests in this repository.

## [Unreleased]

## [2.19.3] - 2026-12-29

A safety fix. If you bottle your beer, please update.

### Fixed

- **A beer that is stuck no longer passes for a finished one.** The warning before bottling asked for two
  equal readings, and a beer that stops too high gives exactly those. It now says that equal readings are
  not enough there, what to check and what to do, and how much CO2 the rest could still make in the
  bottle. That is counted with the sugar, and the warning stays on the batch while the bottles stand.
  If a high final gravity is right for your beer, you say so once and it is kept.

## [2.19.2] - 2026-12-29

Nothing changes in how HoppyBrew works. This version tidies what comes with it.

### Changed

- **The licence travels with the image.** The image now carries HoppyBrew's licence, `NOTICE` and the
  licence notices of every library in it (`/home/app/licenses`). The licence is named the same way
  everywhere: the GNU AGPL, version 3 or later.
- **Settings → About links to the source of the version you are running**, not to the newest one.
- The documents say in one way how you can help: ideas, bug reports and better translations are welcome
  as issues; code from outside is not taken for now.

## [2.19.1] - 2026-12-27

2.19.0 was stopped before it was published, because of this fault. This version has everything in it.

### Fixed

- *Make it mine* shows the figures of your version again and can save it. The server refused both,
  because the page sent it a field of the original recipe that a save may not have.

## [2.19.0] - 2026-12-27

### Changed

- **The Products page knows a product by every shop's name for it.** What each shop calls
  something else is one card, with the lowest price of all shops and how many shops have it.
  Browsing and searching show the same list: words in any language, a category, a shop or a tag
  only narrow it. It uses the whole screen, and the Back button returns to the place you left (#416).
- **A product's page has every shop's price for every size in one table**, compared by weight or
  volume, with old harvests and packs past their best-before marked and never called the lowest.
  Beside it are what you have at home from any shop, what can replace it and what goes with it.
  A listing that is something else can be taken out, and put back (#416).
- The table, grid and grouped views of the Products page, its filter by match status and the
  selecting of several products are gone with the old page. Export writes every shop's listing
  behind the list on screen. Match All is on the Suppliers page.
- `GET /supplier-products/catalogue` replaces `/supplier-products/grouped`, `/search`, `/stats` and
  `/supplier-products/{id}/comparisons` in the API.

### Fixed

- **The day a shop's prices were read moves only when a price is read or typed.** Editing the name
  of one product made every price of its shop look new, and *Make it mine* offered shops with
  prices older than 60 days as if they were fresh (#416).
- A price history no longer subtracts one currency from another, and the same figure in another
  currency is kept as a new price. Packs are no longer added to grams under **In your brewery**.
- **Things that differ in one word are no longer one product.** Peated and smoked malt, 80 % and 88 %
  lactic acid, two hops in one name, the liquid and the dry yeast of one number, the types of a keg
  coupler and a thing with or without a part each have their own card and price, and *Make it mine*
  does not buy one for the other (#416).
- **The lowest price is one you can buy at.** A price that a shop took off or that a deactivated shop
  had is still shown, but is not the lowest. 1/2 kg is no longer read as 2 kg, nor 1.000 crown caps
  as one, and a price you correct replaces the old one (#416).
- **The size you choose goes on the shopping list**, with its own price: 250 g of a hop is no longer
  listed as a pack of 100 g. What you have at home without a link to a product is found by its name on
  the product's page (#416).
- **The product search answers what you typed.** "Stainless" or "gypsum" no longer lists things that
  only might be it. A size, "34/70", "pellets" and the names of salts and acids in other languages
  are found (#416).

- **New Batch checks the stock of a recipe that has an ingredient without a name.** The check failed
  for the whole recipe; now it shows "Unnamed ingredient" and checks the rest.
- **Notes keep their lines.** The description of a recipe, and the notes of a mash, a water profile
  and a fermentation step, ran together into one block.
- **Two people in one recipe no longer undo each other.** A second save from the same page, or
  the box of one ingredient, wrote old figures back over what somebody else had changed. Now
  only what you changed is saved. If both changed the same thing, you are asked (#339).
- **The ABV follows when you change the OG or FG of an imported recipe.** It kept the ABV of the
  file: 1.080 and 1.016 went on showing 5.2 %, now 8.4 %. The Notes card shows the new
  gravities too (#338).
- **One batch volume, and calories per litre.** An imported recipe showed the volume of the file
  beside the one you had changed it to. Calories a file gives per 12 ounces are converted when
  it is imported, and go when you change the OG or FG they were for (#373).
- **Three changes that did not reach a recipe's figures now do.** A lower yield of a malt that
  also has a potential, a shorter boil for a first wort hop without a time of its own, and a
  sugar renamed to lactose, which yeast leaves alone (#374).
- **A boil hop changed to a dry hop keeps its days.** An imported hop boiled 5 minutes and changed
  to 5 days of dry hopping was shown as 0.1 hours (#370).
- **The scaling preview has the recipe's own units and figures.** One pack of yeast, 5 ml of lactic
  acid and a tablet were all "g", and a recipe without a typed OG had no OG, FG or ABV (#372).
- **Scaling a recipe no longer promises a recipe history.** There is no page for one. It now says
  which size to scale back to for the old amounts (#371).
- **The style comparison says "below" when a beer is under a style's only limit**, not "above" (#405).
- **A sweet cider is not called finished because of Campden.** Stopped with Campden alone, or
  sweetened with something the yeast leaves alone, it keeps the warning that bottles can burst,
  also on the Conditioning page, and is no longer told to stand warm. With sorbate the packaging
  sheet asks for two equal readings until it has them: sorbate does not stop a yeast that is
  still working (#337).
- **The warning about bursting bottles stays when a batch is Complete**, on its page and on the
  Conditioning page. The bottles are the same (#365).
- **The Complete page and the Conditioning page give the same carbonation**, also after a
  reading of the keg's gauge or with your own figure for the CO2 at packaging. A stabilised cider
  gets no figure from sugar its yeast leaves alone (#368).
- **A lager that stood cold for weeks is counted by how warm it once was.** The CO2 that left it
  then does not come back in the cold, so it was said to hold too much (#369).
- **A reading taken in the fermenter on packaging day is not the keg's or the bottles'
  temperature**, also when the packaging is recorded days later (#364).
- **Bottles are not called too cold because of the fermenter's or a keg's temperature.** With
  no temperature recorded for the bottles, 20 °C is assumed and named as assumed (#366).
- The box for the temperature of bottles says that it counts from the day they were bottled, and
  that a move to the cellar is an **Add reading** (#367).
- Saving a new keg temperature no longer rounds a carbonation target such as 2.45 (#404). It is
  shown as 2.45 on the packaging sheet and the Complete page too, and a mash pH of 5.35 from an
  import as 5.35.
- **Brew again counts the yeast for the new batch.** Litres, gravity and viability you typed in the
  yeast calculator stay with the batch you typed them for. The Yeast card says so when it counts
  for another size than the batch's (#332).
- **The mash alarms no longer ring late.** A ramp your equipment learned is not added before the
  first step any more, as the mash starts there. The planning page counts with the learned ramps
  too, so it shows the same total as the brew day (#333).
- **A mash alarm on a locked phone comes on time after a step was changed.** The server read the
  steps in no fixed order, and the changed one could count as the last (#356).
- **What you enter without a connection is kept while HoppyBrew restarts.** Behind some proxies the
  answer meanwhile is "404", and the app took that for a deleted batch: a mash pH of 5.4 and an OG
  of 1.052 were gone. They wait on the phone until HoppyBrew itself has answered (#424).
- **Every device rings for a hop addition.** Once a computer had rung, a phone opened a minute later
  stayed silent. Now each rings once, for all alarms of the mash and the boil (#425).
- **Nothing rings for an addition that is ticked off**, neither the page nor a message on your
  phone (#429).
- **Done, pressed on an older page, no longer restarts the wait after Campden.** Treated at 18:00 on
  the phone, and Done on the computer at 08:00 moved the end of the 24 hours by 14 hours. The page
  now says that it is recorded, and when. The time has its own button (#430).
- **Start Brew Day takes the ingredients from stock also when the connection drops at that
  moment.** The brew day had started, and nothing said that no stock was taken (#428).
- **Water typed without a connection no longer replaces a newer plan.** 14 L that waited on a phone
  came back over the 18 L set since, even while you were mashing. The newer figures stay, a brew day
  that has started keeps its own, and you are told. The same goes for the yeast calculator and the
  style (#427).
- **Android shows the notification of a brew-day alarm.** Chrome there does not let a page show one,
  so with the screen on another app only the sound was left. A tap on it goes back to the brew
  day (#431).
- **One reorder number changed no longer takes back the other.** With the Reorder Point set to 5 kg
  on the phone, a new Reorder Qty saved from an older page put the old 2 kg back (#432).
- **Mash ramps saved from an older page no longer replace those of another brew.** They join what the
  equipment has learned by then.
- **A half-finished stock count is offered to the one who counted**, and no longer to the next person
  who signs in on the same phone.
- **"Not saved yet" stays until that batch is saved.** Saving another batch took it away.
- **Mash steps can be moved.** The menu of a step has **Move up** and **Move down**, so a rest you
  add later can stand before the others. The ramp to the boil stays last by itself (#357).
- **Saving the mash ramps twice counts the brew once.** Correct a typing mistake and save again: only
  the last numbers count. **Profiles → Equipment** shows the heating times your equipment learned,
  with a button to forget them (#355).
- **Planning says when your equipment could not be loaded**, with a button to try again. It no
  longer works out the water with standard losses in the meantime (#358).
- **Sugar and extract are on the list of the boil.** On brew day they stood between the malts to
  grind and nowhere at the boil. Salts and acid for the mash are on the Mashing card too (#403).
  A first wort hop, which goes in before the boil, stands before them.
- **A sweetened cider that ferments again gets its full ABV.** 1.050 to 1.000, sweetened to
  1.015 and dry again is 8.5 %, in the final ABV and in what is saved, not 6.6 %. A batch
  packaged before gets it when its packaging record is saved again (#341).
- **A sweetened cider has one attenuation.** Dry again after the sugar, it was 130 % on the
  fermentation page and 100 % in the results. Now it is 100 % everywhere: the sugar you added
  was not in the OG. A cider that ends at 0.998 has 104 %, as the formula gives (#341).
- **The dashboard and the batch page say the same ABV of a sweetened cider.** The dashboard's
  dropped after two days when "Gravity before" was left empty (#351).
- **"Hitting the plan" leaves out a sweetened cider whose gravity before the sweetening is not
  known.** It was counted as badly fermented (#395).
- **Water Adjust reaches every water its salts can make.** With magnesium in the target it did
  not count the sulfate of the Epsom salt: too much gypsum, too little calcium chloride, and
  a hint that it could not be done better (#340).
- **An addition from the library keeps its unit.** Adding one to a batch saved 2 ml of lactic
  acid as 2 g and one Campden tablet as 1 g. You can now also choose grams, ml or items there,
  and a tablet stays one in the recipe editor too (#376).
- **Honey malt counts in the mash pH.** It was left out as if it were honey: 4 kg of Pilsner
  malt with 1 kg of it is 5.62 in soft water, not 5.75 (#377).
- **A water profile says that the alkalinity is not used in the calculations**, and how much
  bicarbonate it is: 200 ppm as CaCO₃ is 244 ppm of bicarbonate.
- **A new date in the Brew Schedule counts everywhere.** Brew Day, Keg Day and Ready to Drink
  moved there stayed on the old day in the calendar and on the dashboard. A brew or a packaging
  that has happened keeps its day, and the window says where to correct it (#393).
- **The Batches list shows what you measured.** OG, FG and ABV were a dash for every batch
  (#394).
- **A soft water is called soft everywhere.** With 15 ppm of sulfate and 4 of chloride it was
  "Soft" in the list and "Hoppy/Bitter" when opened (#406).
- An ABV you typed for a sweetened cider is the final ABV on both cards. For a cider, "Brew
  again" gives juice in litres and names no water, and the dashboard says "Must day" (#407).
- In the Americas, a tasting written down later no longer takes the place of a newer one (#407).
- A fermentation step of 2.5 days is on "day 3 of 3" on the dashboard, not "3 of 2", and "In
  progress" counts the litres that were packaged, not the planned ones (#411).
- A batch moved back to fermentation is no longer announced as ready to drink (#411).
- A batch calendar exported again replaces the days that moved. Files from before this version
  are not replaced: delete those events once (#411).
- **Old orders keep their names.** Deleting a product, a shop or a stock item no longer takes
  its name out of your orders and your shopping list: a line keeps what was ordered and from
  which shop, and Spending still counts it there. The question before deleting says how many
  orders have it. Names that were lost before this cannot be brought back (#344).
- **A part delivery no longer looks like a lower price.** 500 g of a hop for €30.00, and next
  time 200 g of it for €12.00 because the rest did not come, is €6.00 per 100 g both times on
  the Spending page. It said €2.40 (#345).
- **Put back on the list, an item is in no order total.** The Orders page counted it on as
  ordered, and an order whose other items had arrived never became Received (#382).
- **An order around New Year counts in your year** on the Spending page, as it does on
  Orders, and not in Greenwich's (#383).
- **One price for one item.** The shopping list, the item's page and the dashboard count what
  you paid, else the item's own estimate, else the shop's price (#384).
- **Free is a price.** Something you ordered for €0.00 goes into stock for €0.00, and not for
  the shop's price (#385).
- **Saving one form of a shopping list item no longer empties the other.** What you typed in
  the details is saved with the step, and an order form you began stays as it is (#401).
- An item that is put back on the list and ordered again gets the VAT rate of today, and an
  order shows a total in the shop's currency only when every line has its price in it (#409).
- **"Closest to the original" takes the nearest replacement, not the cheapest.** For a pale ale malt
  it bought Pilsner malt, with Maris Otter in the same shop. For a big brew it even left out what
  the recipe asks for: 100 litres of an extract beer became one with a mash, to save money.
- **Acidulated malt in place of lactic acid is found in your shops**, and so is lactose that a
  recipe counts as an addition. Shops have them among the malts and the sugars, where Make it
  mine did not look, so it said "not in your shops".
- **Make it mine says why it does not buy something.** An ingredient HoppyBrew does not know, or
  one that is sold out or has no price, was "not in your shops", also when a shop had it. The
  reason is on the shopping list too.
- **Tablets follow the size in Make it mine.** One Campden or clearing tablet for 20 litres
  stayed one tablet for 50 litres. It is 2.5 now, and the page shows it.
- **A first wort hop without a time is weighed by the alpha acid of its pack**, as every hop
  that boils long. 20 g at 12 % became 20 g of a hop with 6 %, so the beer lost half of that
  bitterness.
- **Make it mine counts with the efficiency of the equipment you brew on** when the recipe has
  none of its own. It showed the gravity at 75 %, such as 1.060, and saved a recipe that gave
  1.048 on equipment with 60 %.
- **Make it mine speaks Slovak and Czech throughout.** How near a replacement is, amounts and
  packs, the name of your version and what a line on the shopping list is for were left in
  English. Deleting a shop said "3 produkty and 0 záznamov".
- **The notes with a replacement are in Slovak and Czech.** What a malt or an addition is, and
  what changes in the beer when you use another one, was in English in Make it mine.
- **"Use mine" is there only when it does something.** For a replacement whose amount cannot be
  worked out, such as acidulated malt for lactic acid, a click changed nothing.
- **Make it mine buys nothing for a gram your shelf seems to miss.** What came from the shelf
  was rounded, so with 50 kg of malt at home a whole kilo could still be bought for the last 0.3
  g.
- **A shared recipe with liquid malt extract has the right strength.** The file called the
  extract grain, so others got a weaker beer than your recipe page shows: 1.040 instead of
  1.055 in one example. Sugar marked "add after the boil" is now said in the file as well, and
  no longer raises its original gravity (#350).
- **An imported BeerXML recipe has the gravities it is planned with**, not the ones measured in
  one brew, and the import says when a file has both (#390).
- **A BeerXML file that lacks one of these gravities** keeps the measured one, and the import now
  says so. When the file has an OG and an FG but no ABV, it is worked out: 1.046 and 1.010 are
  4.7 %, not "--" (#390, #415).
- **The carbonation of an imported recipe is kept.** The volumes disappeared when a BeerXML file
  had a text beside them, and always from Brewfather, whose days of fermentation were lost too.
  A step a recipe has no place for, such as a cold crash, is named after the import (#392).
- **Importing a style list updates your own styles.** It added a second one with the same name,
  which could be neither changed nor deleted. Styles from your own file can be changed and
  deleted now, also those imported before (#391).
- **The AI chat knows the units of what is in a batch**: 5 ml of acid, not "5" (#398).
- **The AI chat no longer turns a 60 minute hop into 60 days of dry hopping.** When it moves a hop
  between the boil and the fermenter, HoppyBrew asks it for the new time (#400).
- **A lost administrator password can be reset when the account is not called "admin".** The log
  says when no account has the name that was set, and which administrators there are. The
  [installation guide](docs/install.md) has the steps (#396).
- A Brewfather batch bottled in Australia or New Zealand gets the right day, and a tasting rating
  from BeerXML is shown out of 50: 41/50, not 41/5 (#410).
- **An update keeps your own settings.** The installation guide told you to replace the whole
  `compose.yaml`, and your port and other changes went with it. Now you change only the version
  number in it. [The guide](docs/install.md#later) also says how to go back (#397).
- The README says how to sign in as a demo user after **Look around first**, where no passwords
  are printed (#413).
- **Ask the AI chat for two new recipes and you can save both.** The second no longer takes the
  place of the first. The chat also knows which day it is where you are, and the photo reader
  reads ".5 %" as 0.5 %, not 5 % (#414).
- **The calories an import stated go when the recipe becomes stronger or weaker**, also when you
  change its malt or take over a change from the AI chat. They stayed those of the old recipe.
- **A hydrometer you deleted no longer counts as a reading by hand.** The warning before
  bottling stays when you delete a broken hydrometer and the other one still says that the beer
  is not finished. The readings of a deleted device are a line of their own on the chart (#336).
- **One calibration point no longer makes a beer look finished.** A hydrometer calibrated with
  only the original gravity read a beer of 1.020 as 1.008. It now reads about 1.020, also with a
  calibration you saved before; press **Recalculate this batch's readings** for the ones already
  stored. The page says that one point is sure only near its own gravity (#334).
- **A gravity unit that was set wrong can be put right.** Correct it on the device, and HoppyBrew
  offers to work out the stored readings again. The fermentation page also says when a device set
  to degrees Plato sends specific gravity: 1.050 was shown as 1.004, a finished beer (#335).
- **Pressure that is switched off in a fermentation profile no longer counts.** The packaging
  sheet took the old 12 psi and asked for about half the priming sugar (#363).
- **Steps of a fermentation profile keep their order when others are deleted.** After deleting
  two, a changed cold crash could end up before the dry hop, and a new step before the last (#360).
- **A note typed with "Hide and add a note" is always kept**, also when the same readings were
  hidden before (#361).
- **The fermentation page says when a hydrometer is inactive** and its readings are not stored,
  instead of "last reported 2 min ago" (#362).
- **A hydrometer put on the next batch is no longer reported as silent** before it has reported
  there once, on the phone or on the dashboard (#399).
- **A beer keeps the fermentation plan it was started with.** A profile changed or deleted for the
  next brew also changed every batch that had ever used it: the plan, the target line, the notes on
  the timeline and the CO2 in the bottles. Now only batches that have not started follow the change,
  and the profile's page names both. A button on the Plan view takes the change over for a beer that
  is still fermenting (#359).
- **A note on a task saves the note only.** It also sent back the old date of the task, and a brew
  day moved on another device meanwhile moved back (#426).
- **An ingredient kept as two stock items is taken from both.** 1.2 kg of malt left and 4 kg
  bought for the brew are 5.2 kg. A brew of 5 kg took all of it from the newer one, so your
  stock said -1 kg and 1.2 kg. Now one is empty and the other has 0.2 kg. The list on brew day
  adds them up too, as planning does (#342).
- **Planning asks before it deletes what you have ordered.** One press on the cart beside an
  ingredient deleted the line, with its price and order number, also when it was on its way
  or ordered for another batch. Now HoppyBrew says what was ordered, for how much and for
  which batch, and asks. So does the box for the amount of malt on order (#343).
- A step of a cider's must day that you open while the page is loading stays open.
- **What is ordered for one batch no longer counts for another.** 100 g of a hop on order for one
  batch were "Incoming" on every batch with that hop, so nobody ordered the second 100 g. Now it
  says under the ingredient whose they are, and the hop is still to be ordered. Two planned batches
  that need the same stock are told about each other when it is not enough for both (#381).
- **Tablets are counted.** A recipe says "3 items" and the stock "1 pcs", and nobody compared
  them: 1 tablet was enough for 3. Now New Batch says that 2 are missing, two additions of a
  tablet are added up, and a bigger batch says that it needs more (#378).
- **Stock under a shop's name is offered when your own is not enough.** With 1.2 kg of Munich
  Malt left and 4 kg on the shelf as "Munich malt 1 kg", planning said that 3.8 kg were
  missing. Now it asks whether the two are the same. **Use this stock** adds it to what is
  left, and the brew takes from both (#380).
- **A brew day started again takes what is missing from stock.** A 20 L batch took 5 kg of
  malt, went back to planning and became 40 L. Starting it again took nothing more and said
  nothing. Now the list shows "Take 5 kg more", ticked, and planning says "5 of 10 kg taken"
  instead of "Taken" (#379).
- **What you recorded by hand for a batch is not taken again.** 50 g of a hop written down with
  Record Usage for a batch were ticked in the batch's own list too, so 100 g left the stock.
  The list now says what was recorded and takes only the rest. A stock item's page shows
  0.3 kg, not 0.30000000000000004 kg, and so do the recipe and product pages (#408).
- **What you choose while planning is saved, or says that it is not.** Without a connection
  the equipment, the water, mash and fermentation profiles, the style, the yeast calculator
  and the batch's name, number and brewer stay as you chose them, the page lists them as
  **Not saved yet**, and they are sent when the connection is back, as on brew day. A choice
  the server refuses goes back to the saved one. Planning no longer shows a profile that only
  this device knew (#352).
- **The page of a batch stays when a slow answer for another one arrives.** Tapping the wrong
  batch and going back could empty the right one a few seconds later, with what you had
  typed (#353).
- **A page left open no longer moves a batch back.** When the batch was moved on another device
  meanwhile, "Move to conditioning" and the like say so and show it as it is now (#402).
- **The stock check on New Batch counts for the size in the box**, as the batch gets the
  amounts, and not for the recipe's own (#354).
- **Cancel in Select Style leaves the batch's style as it was**, and a new recipe with OG and
  FG shows its ABV at once (#415).
- **A new or edited product or reference, and a new batch, ask before you leave** with
  something typed and not saved (#415).
- **The colour unit from Settings counts everywhere**: in a batch, in the style comparisons and
  in the scaling window. One malt was 2 SRM on the recipe and 4 EBC in its batch (#412).
- **An account that made profiles can be deleted**: Delete asks who gets its recipes, batches
  and profiles, and says what goes with the account (#412).
- **Many requests at the same moment** get their turn, instead of making HoppyBrew stop answering.
- **One product no longer throws away a shop's other new prices.** When a price update met a product
  it could not save, up to 99 products read before it lost their new price, and the message still
  counted them. Now only that one is left out, and named. A product on two pages of a shop is saved
  once (#346).
- **Two sizes with one product number stay two products.** "Citra 100 g" and "Citra 1 kg" with the
  same number became one, and every price update wrote two price changes that never happened (#347).
- **Make it mine reads the right pack size.** "Dry yeast 11.5 g (for 20 l)" counted as a pack of
  20 litres, and half a kilo of malt extract "for 5 l" as 6.75 kg, so you got one pack instead of
  twelve. The litres of beer a product is for are no longer its size, and a name with two different
  weights is not bought by a guess (#348).
- **Unmalted wheat is no longer sold to you as wheat malt.** It has almost no enzymes, but was
  "the same" in Make it mine, and on the malt's card in the product search. Make it mine now offers
  it as a makeshift that says so, and finds it for a recipe that asks for it. Unmalted oats are no
  oat malt either (#349).
- **Make it mine tells dry yeast from liquid yeast.** A dry yeast from a maker known for liquid
  yeast was bought as packs of liquid, and the liquid yeast of a small maker as a sachet, a third
  too little. "Dry" or a weight in the name now makes it dry, and when the shop does not say, the
  page asks you (#386).
- **Make it mine keeps millilitres as millilitres.** 6.5 ml of lactic acid became 6.5 g, and the
  acidulated malt it offered instead 6.5 g too, where some 170 g are needed. A replacement that is
  dosed in another way now has no amount, and the page says that you have to work it out (#375).
- **Dissolved calcium chloride is no longer sold to you as the dry salt.** A 33 % solution counted
  gram for gram, which is less than half of the calcium. It is now a replacement with its own amount:
  8.7 ml for 5 g of the salt (#387).
- **The product search no longer puts different things on one card.** Caramel malts of 30, 120 and
  300 EBC were one product with one lowest price; now each colour has its own card, and one whose
  colour the shop does not state is not compared. Spalt is not Spalter Select, Whitbread Golding is
  not East Kent, and a gas disconnect "for a beer keg" is a gas disconnect (#388).
- **The lowest price in the product search is now the lowest.** Packs in pounds, ounces and dekagrams
  are compared too, a yeast sachet is compared with a 500 g pack by weight (4 euros for 11.5 g is
  34.78 for 100 g), and sugar or malt extract without its pack size is not called the cheapest. A
  price in a currency without an exchange rate is shown, but no longer counted as euros, here and
  when you sort by price (#389).
- **A beer that ferments below 1.000 keeps its final gravity.** A very dry saison or brut had no
  expected FG and ABV when its recipe ends at 1.000 or lower. Packaged at 0.998 with an ABV of your
  own, 7.0 %, it was shown as 1.001. Now the FG you measured is shown.
- **The AI chat gets the figures of the batch as you planned it.** With 6 kg of malt instead of the
  recipe's 4.5 kg the planning page showed an OG of 1.067, and the chat was told 1.050.
- **The results of an imported batch follow your corrections in every box.** After a new FG, OG or
  volume, the attenuation, the efficiency, the gravity before the boil and the batch size were
  still those of the file, beside the new figures on the same page.
- **A copy of a shared recipe keeps the sugar for the fermenter out of the kettle.** The copy
  only had it as a note, so 0.5 kg of sugar added after the boil raised the estimated OG of 20 L
  from 1.043 to 1.053.
- **Sharing a recipe says what is in the way.** An ingredient without an amount went out as 0 g,
  and a recipe with an OG above 1.200 or more than 250 IBU gave an error without a reason. Both
  are now named in the dialog.
- **The Share dialog names what a shared recipe has no place for.** A third stage of
  fermentation, a temperature without days, a carbonation such as "113 g of sugar", the mash of
  your batches and the target water were left out without a word.
- **A kilogram of yeast slurry stays a kilogram in a BeerXML file.** 1200 g of yeast, or 1200 ml
  of acid for a big batch, came back from the app's own file as 1.2 g or 1.2 ml.
- **A BeerXML file says the efficiency of your gear.** A recipe that takes it from its equipment
  went out without one, so elsewhere 5 kg of malt in 20 L counted at 75 % and not at 65 %: an OG
  of 1.058 for 1.050.
- **An addition counted in pieces or spoons comes back whole.** Scaled down and up again, 1
  tablet read "0.9998 item".
- **Sharing a recipe no longer refuses a note for characters nobody can see.** A tab, a line end
  from Windows or a joined emoji gave "must be plain text, without < or >", with neither in the
  note.
- **Malt put back goes first to the stock that went below nothing.** With bags of 4 and 1.2 kg and 10 kg
  typed for 5, the correction to 5 kg left -1 kg in one and 1.2 kg in the other. Now one is empty
  and the other has 0.2 kg.
- **Grams and packs of one hop are not added up.** 100 g and 2 packs were "102 g", and enough for a
  recipe with 500 g. Now it says 100 g, and that too little is there. What one bag is below nothing
  is also missing only once, and of two bottles 3 l are more than 500 ml.
- "Maybe the same" is no longer offered on the planning page for an ingredient of which enough is
  there once you count what you recorded for the batch by hand.
- **50 g on the scale are enough for 50 g** when the hop is counted in ounces. **Adjust** kept
  49.999997 g, and New Batch said that it was too little.
- Correcting the price of an order that came in part takes the price of your stock along, also when
  the two differed by a cent of rounding.
- **An order of free things costs €0.00.** Orders, the order's page and the shopping list showed "–",
  as they do when nobody knows the price (#385).
- **Pending on the Orders page is what is still to come.** Of an order of €100 of which €60 has
  arrived it counted the whole €100. Now €40 is pending and €60 received, as on Spending.
- **Two orders become one only when you say so.** Giving an order a number, or a shop, with which
  there is an order already put the two together without a word, for good. Now HoppyBrew asks.
  An emptied order number is no longer called "Order updated" while the old one stays.
- **You are told which product was not saved.** When a price list is imported, every message names the
  product and not only its row, the message of a shop's update names the products that were refused,
  and when some of the products you add to the shopping list fail, those stay selected.
- **What you receive is added to the item you already have.** Receiving something under the same name
  made a second item in stock beside the first one. It is now one item with each purchase's own price,
  lot and best-before date; another storage place, or a unit that cannot be converted, still gets its own.
- **Prices such as "2.490 Ft" are read as 2490.** On a shop's page the dot was taken for a decimal and
  the product cost 2.49 Ft; in a price list the row had no price. In other currencies "49.900" alone can
  mean two things, so a price list still says it could not be read.
- **A price history does not compare two currencies.** A product that went from 849 CZK to 34 EUR showed
  96% off beside its price, and an imported list with the same product at 100 CZK and 110 EUR took them
  for one price with and without VAT. The note on a changed price now names both currencies.
- **Taking an ingredient off the shopping list in planning shows what is still on it.** With 100 g and
  50 g of a hop on the list, the cart button removed the 50 g and the card said nothing was on order.
  It now shows the 100 g, and pressing it again removes those too.
- **"Make it mine" remembers what you bought when the shop's product is deleted.** The delivery stayed on
  the shelf, but a new batch of that recipe no longer knew it was for its ingredient. It is linked now.
- **Leaving an item of the shopping list asks about what you typed.** Its page has the details and a form
  for ordering, shipping and receiving, and leaving it dropped what was typed without a word. It asks
  now, as other pages do.
- **Deleting a user counts recipes as the recipe list does.** A batch keeps its own copy of the
  recipe, and the dialog counted it: one recipe brewed once was "2 recipes and 1 batch". The new
  owner can no longer be somebody who may only look, there and under "Change batch owner" and
  "Change recipe owner" (#412).
- **The question whether to work out a device's stored readings again has no red button.** It
  repairs them and deletes nothing (#335).
- **"optional" on the cider steps is in Slovak and Czech too**: Stabilise, Back-sweeten and
  Treat must.
- **When the equipment of a batch cannot be loaded, there is one button to load it again.** The
  sentence said "Try again in a minute" beside a button "Try again", and the pencil above opened
  a list that had not come either, with a third (#358).
- **A lager stored at 7 °C is cold storage too.** Only 6 °C and colder was, so a lager that was
  16 °C and stood three weeks in a fridge at 7 °C counted as holding 1.25 volumes of CO2 instead
  of 0.88, and the priming sugar was short by that much (#369).
- **The dashboard says what you can do with a batch that stands still.** A batch 45 days past
  its day and still in Planning was to be archived "if it is finished", and its page has no
  Archive. It now says: start the brew day, give it a new date, or delete it. One further on is
  to be moved on; once it is complete, you can archive it.
- **A keg primed with sugar is spoken of as a keg.** The conditioning page drew a bottle and
  said "Keep the bottles at 18–22 °C", "Test a bottle on" and "the bottles are too cold to
  carbonate". It now says to keep the keg warm for 2–3 weeks, then chill and taste it, and a
  primed keg whose yeast can start again is to be kept cold and checked for pressure. The
  temperature box suggests 20 °C wherever priming sugar has to work; it suggested 2 °C, where
  the yeast does nothing.
- **An ingredient amount typed without a connection is kept.** The page said it was not saved
  and put the old amount back, while every other choice of the plan waited on the device. It now
  stays in the box, is named under "Not saved yet", and is sent when the connection is back,
  also after closing the page. If another device changed the same amount or the size meanwhile,
  that one is kept and you are told.
- What is said when a tasting cannot be saved is in Slovak and Czech too, as "The date of the
  tasting is in the future."
- The page of a fermentation profile no longer speaks of one make of temperature controller, and
  "Brew it again" on a finished cider no longer promises it a mash and brewing water.
- **The app's own notes on a batch speak Slovak and Czech.** On the timeline and the fermentation
  chart, "Status: conditioning", "Treat must" or "Pitched" stayed in English. The button that
  chooses a batch's style did too.
- A gravity saved on brew day stays as you typed it: 1.050 no longer turns into 1.05 in its box,
  and the style card on Planning writes the OG the same way.
- **A text that is too long, or a number that is too large, is refused with the name of its
  field.** A note of 300 characters on an equipment profile ended in "Internal Server Error".
  Now it says that 255 is the most, and what you typed stays in the form.
- **Something deleted on another device while you had it chosen says so.** Saving a recipe with
  equipment that was gone by then was an "Internal Server Error" too.
- **A mash step is added once, however often you press Save.** Pressed again while the first press
  was still being saved, a 45 minute rest stood in the profile twice, and the mash was 45 minutes
  longer.
- **A hop or another ingredient goes on the shopping list once.** Pressed twice in a batch's planning,
  "Add" put 40 g of hops on the list two times, and you bought 80 g.
- **A form that stood open no longer undoes what was changed elsewhere.** You opened a stock item to
  correct its note, somebody else moved its reorder point from 2 to 5 kg, and your Save put the 2 back.
  Stock items, the tasks of a batch, a shopping list item, equipment, suppliers, and water and
  fermentation profiles now save only what you changed.
- **Leaving asks first in the last forms that did not.** A new name on My account, a notification
  or AI chat setting, a note on a video, a pitch time and what you typed at a shopping list item were
  gone without a word when you went to another page before Save.
- **Notification settings that could not be loaded are not shown as empty.** Save on that empty form
  switched the notifications off and removed your server and topic.
- **A backup can be restored with a folder of the disk or the NAS among the uploads.** `lost+found` or
  `@eaDir` made every restore end in "could not be restored". Such a folder now stays where it is. One
  of HoppyBrew's own that may not be moved is named. And a folder that a NAS puts deeper no longer
  stops the second restore (#446).
- **An uploads folder that HoppyBrew may not write to is named.** On a folder of the host that belongs
  to root, a photo, an attachment and a backup ended in "Internal Server Error". Now the message says
  that the folder has to belong to user 1000. So does the log at the start, with the command, and
  `/health` says "degraded" (#448).
- **HoppyBrew on an SQLite file says when it cannot open it.** After an update the shopping list and
  Spending gave an error, or it did not start and gave no plain reason. Now it stops at the start,
  leaves the file as it is and says what you can do. `.env.example` says it before you begin (#445).
- **The installation guide shows the way back after an update.** With the backup from Settings that it
  told you to make, two lines in one file and no other commands. The newer data is kept too (#447).
- **A backup that was unpacked and packed again can be restored.** Some browsers on a Mac unpack a
  download by themselves, and the folder around it made the file "not a HoppyBrew backup" (#456).
- **A setting that cannot be read is named, with an example.** `MAX_BACKUP_SIZE=10GB` stopped the start
  with "invalid literal for int()", and with `RATE_LIMIT_DEFAULT=300` every page failed. Settings for
  yes or no take `yes`, `on` and `1` as well as `true`, and one left empty has its default. A word
  they do not know stops the start and is named (#456).
- The guides say that a `$` in a password is written as `$$`, and two commands in them work as they are
  written (#456).
- **Your own gravity reading counts before the hydrometer's when you package.** It did not as soon
  as a fermenter was chosen for it, which the form asks for. The hydrometer says 1.010 and your
  sample 1.024: now you are warned. With two fermenters it counts for the one you took it from. It
  holds for readings you typed in before too (#419).
- **The priming sugar goes by the pressure of the warm days.** In the first hours of a cold crash
  the beer is still warm, and the packaging sheet took the pressure of the crash. After six days at
  22 °C and 12 psi, then 20 psi, 20 L got 37.9 g for 2.4 volumes; 75.0 g is right (#433).
- **A hydrometer on the bench no longer speaks for the beer.** Lying flat, its temperature counts
  neither for "above plan" on the dashboard nor for the CO2 that is left in the beer. Rinsed in water
  of 46 °C before packaging, it made that the fermentation temperature (#436).
- **A gap in the readings is no reason to delete one.** The dashboard called a gravity odd when it was
  more than 0.010 from the one before, also after two days without a reading, or when your own
  sample differed from the hydrometer. It now goes by the time between them, and only compares a
  hydrometer with itself (#434).
- **"Stopped reporting" rings once.** When the ntfy server took the message but answered too slowly, it
  was sent again every five minutes, 12 times in an hour for one silent hydrometer (#435).
- **The day you package is your day, also in America.** Kegged at 19:00 in Los Angeles, the beer was
  in the keg since the afternoon of the day before, so its carbonation ran ahead. A stock count in
  the evening was dated the evening before, an order with a day and no time counted for the day
  before, and Home Assistant called a beer ready the evening before: add `?tz=America/New_York`,
  your own time zone, to its address (#443).
- **Recalculating a hydrometer's readings moves the ABV of a sweetened cider with them.** When the
  gravity before the sweetener came from the hydrometer and went from 1.008 to 1.006, the batch
  kept 5.51 % while the figures beside it said 5.77 % (#437).
- **Recalculate asks before it changes finished beers.** From the settings of a hydrometer it goes
  over every batch the device ever measured. It now says first how many readings in how many
  batches get another gravity. On a batch's own page it does that batch, as before (#439).
- **The fermentation page follows the hydrometer while it is open**, every five minutes as the
  dashboard does. It showed the figures of when you opened it (#455).
- **An old gravity says how old it is.** When only temperatures came since, the dashboard shows
  "Gravity · 30 h ago", and the card on the Stats view the time of the gravity (#455).
- Going back to fermentation says that packaging disconnected the hydrometer. "Still falling" says
  so when it comes from a hydrometer that is no longer on the batch. After a server stop, a silent
  hydrometer is given time to report before your phone says that it stopped (#455).
- **The Readings view of a long fermentation no longer freezes.** It drew every reading, and all of
  them again at each tick: 5 to 10 seconds on a phone with 8,000. It shows 200, and more when you
  ask. "Select all" and the filters are about all of them, as before (#442).
- **One more addition of the same hop through the AI chat leaves the others alone.** With 20 g at
  60 minutes and 30 g at 10, a new one at 20 minutes took the row of the last, which lost its alpha
  acid: 21.2 IBU instead of 29.2 (#422).
- **Half an ounce scaled to twice the size by the AI chat is one ounce.** An addition of an imported
  recipe printed as "0.5 oz" was saved as "28.35 oz", and "1 tsp" as "9.86 tsp" (#420).
- **A change by the AI chat leaves the sugar after the boil and the water alone.** Accepting one hop
  cleared the mark of an imported honey that goes in after the boil, and the next 0.1 kg of malt
  moved the OG from 1.050 to 1.060 instead of 1.052. Saved as a new recipe, its water was gone too.
  Whoever saves a whole recipe through the API keeps the mark as well (#421).
- **"Make it mine" counts a sugar that goes in after the boil as the original does.** With the same
  ingredients it said OG 1.059 instead of 1.051, and the mark was gone in your version (#421).
- **A change by the AI chat no longer shortens a long note.** It is shown only the start of one, and
  what it sent back took the place of the whole note.
- **The AI chat hears when a hydrometer is set to the wrong unit.** One set to Plato that sends 1.050
  and 1.040 reads like a finished beer, 7.3 % with 93 % attenuation. The fermentation page warned,
  the AI chat did not. It now gets the page's warnings and none of those gravities (#423).
- **Two hydrometers in one batch are two fermenters for the AI chat**, no longer one line that mixes
  both.
- **The card of an AI proposal says what is far outside the usual.** 4 kg of hops, a hop boiled ten
  times as long as the boil, 500 g of gypsum, ale yeast at 45 °C, sorbate before fermentation or
  more CO2 than an ordinary bottle holds each came without a word (#450).
- **"0 days" beside "60 minutes" is a hop boiled for an hour.** It became one of zero minutes, and
  30 IBU became none (#450).
- **An AI proposal can be saved as a new recipe after its stock item or style was deleted.** It
  gave an error every time. It is now saved without that link (#450).
- **Five things the AI chat had wrong.** A malt colour without its unit is EBC: 0.5 kg at 150 in 20 L
  is 16 EBC, not 31. An earlier question says which batch or recipe it was about, so an old "it has
  finished" is not taken for the batch you opened since. Nine look-ups at once no longer end the
  answer. After much reading it can still hand over its proposal. A fermentation profile whose
  pressure is off is shown without pressure (#449).
- **Small faults of the AI chat.** A question never goes to the chat you just left, the chat pressed
  last is the one shown, and a deleted one closes. An answer that stops after "Let me look that up"
  says so. An amount you have not filled in is told as such, not as 0 kg, and with 230 recipes it
  hears of 230. "Too many questions a minute" is no longer shown as "no credit", nor a chat that is
  too long as a set-up problem. "80 proof" on a label is left empty, not read as 80 % (#458).
- **Sugar added after the boil is in the ABV.** It is not in the OG, which is read before it goes in,
  and its alcohol was missing: 4.5 kg malt with 0.5 kg honey after the boil in 20 L was 5.1 %, now 5.8 %.
  Recipes, shared copies, imports, the fermentation chart and the final ABV of a batch agree, and say
  that it is counted. A figure stored before says that it leaves it out (#453).
- **The dashboard says when the last phone alert was not sent.** One that arrived had no tick, and one
  that failed looked almost the same (#444).
- **A cider that was not treated no longer says, in Slovak and Czech, that saving failed.** Three steps a
  viewer reads said it: stabilising, back-sweetening and treating the must (#451).
- **An import says in Slovak and Czech what it left alone, and why.** A batch, a recipe or stock that is
  there already was explained in English (#452).
- **Texts in Slovak and Czech put right.** Packs and pieces have their own words in stock, orders and the
  shopping list ("2 bal.", "3 ks"), a few words that were still English are translated, two sentences no
  longer take you for a man, and one thing has one name everywhere. In every language, the dashboard
  and the packaging warning write a date as "3 Nov 2026", not as 2026-11-03 (#457).
- **The calendar follows the day.** Left open over midnight it stayed on yesterday, also on Today; Week and
  back to Month could land in another month; and in New Zealand and Australia the brew of the day was
  missing from the yearly record until midday. The batch timeline opens on the active batches, where all
  of them on one axis cannot be read after some years (#454).
- **Carbonation advice in Fahrenheit too,** where that is chosen: the estimate, the conditioning page and the
  packaging sheet had some temperatures in Celsius only. A new mash profile asks for the weight of the
  tun in kilograms, and the hops of a batch in planning lost a column that never had a figure (#460).
- **What expires soon is shown while you can still use it.** Manage inventory listed only the five
  items that expired longest ago. The ones you can still use in time are on top now, the soonest
  first, and a button shows all of them. The same for what is low (#440).
- **The history of a stock item goes back to the first purchase.** It stopped at 50 rows without a
  word, so a wrong price from an older purchase could not be corrected. **Show older** brings the
  next ones, and "Used in Batches" and "From Orders" name them all (#441).
- **Recipes and batches without an owner no longer go to an account that may only look.** It could not
  change them. **Assign unowned data** stands only beside the others now, and such an account is no
  longer offered **Create** for a mash or fermentation profile (#459).
- **Juice in a beer counts by its litres.** The estimated OG took 2 litres of juice for 2 kg of malt,
  about six times too strong. In a BeerXML file, which knows kilograms only, 2 litres at 1.050
  are 2.1 kg now, and HoppyBrew reads them back as litres (#461).
- Saving what was packaged when the batch has moved on to another phase says so in plain words, and
  that nothing was saved (#461).
- **The style picker lists every style that fits**, not the first 50 without a word (#460).
- In the box of an ingredient, the unit of the time is called **Unit of time**. There were two
  boxes called "Unit" (#460).
- **"Make it mine" and the carbonation guide ask before you leave** with changes that were not saved.
- **An ingredient ordered from a shop in a currency without an exchange rate** goes on the shopping list
  without a price. You are told so now, with the price the shop asks.
- **The stock is worth what you paid for what is still there.** Four sacks at 0.90 a kilogram that are
  long brewed no longer pull down the price of the one at 2.40 on the shelf: it is worth 60.00, not
  30.00. The oldest is taken to be used first, unless you named the lot. The average cost, the
  value of each category and the price offered with a new purchase follow (#438).
- Stock whose price is not known is named under **Total Value**, as it is not in it (#438).
- **Stock you use is booked on the batch you mean.** Record Usage asked for a number that only
  the address of the batch's page has, so "2" for American IPA, Batch #2 went to another beer.
  Now you pick the batch from a list, the ones still going on first (#462).
- **Remove calibration and New token ask first.** One press threw away the points you had
  measured, or cut a hydrometer off in the middle of a fermentation. The question says what
  will happen (#464).
- **A stout is no longer told that roast is not typical of its style.** Style Match looked for
  roast, smoke and sourness where the styles in the app say nothing about them, so a Dry Stout
  at 96 % by its figures got 67 %. Now it goes by the name, the category, the colour and the
  short description, and takes nothing off for what is not known (#463).
- **"Total duration" of a fermentation profile counts the ramps.** Steps of 5, 3 and 2 days
  with ramps of 1 and 2 days said 10 days, beside a chart of 13. Now it says 13 everywhere
  (#466).
- **"Select Style" on the planning page gives the same match as the recipe page.** It left out
  the colour, so for a German Pilsner a porter stood above the pilsner. Now both pages give one
  figure for one beer (#465).
- **"Print Brew Sheet" prints a brew sheet.** The water, malts, mash steps, boil additions with
  their times, whirlpool, yeast and cleaning are on it, with boxes to tick. It printed the open
  screen, with its menus and only the step you were at (#467).
- **A row opens its item wherever you press it.** Recipes, stock items, suppliers, equipment,
  purchases, order lines and the yearly record lit up under the mouse, but only the name opened
  something. The name is a link for the keyboard (#468).
- **Small faults on several pages.** Going back keeps your search on Recipes, Batches, Styles,
  Suppliers, References and the profiles. A long name in one piece no longer pushes buttons off
  a phone screen. "Schedule" finds its card for a batch past planning. A window no longer asks
  about something you did not type, a list that could not be loaded no longer says "0 of 0",
  and the scraped products of a shop fit a phone (#468).
- **Beer styles, calendar events and sort headings work with the keyboard.** The water boxes on
  planning, the notes and the searches have a name for a screen reader, and the days of another
  month in the calendar are easier to read (#469).
- **Correcting one box of a purchase saves only that box.** The dialog sent all of them, so one left
  open could put an old price or supplier back over a newer one.

## [2.18.0] - 2026-12-27

### Added

- **A product search that knows one product under many names.** Type it in English, Slovak,
  Czech, Hungarian or German on the Products page: "liquid ball lock", "ball lock nápoj" and
  "ball lock italoldali" find the same disconnects. Each product is one card with every shop's
  price under it, the lowest in stock marked. Hops are compared per 100 g, malt and sugar per
  kg. A card says how sure it is: **The same product**, or only **Can replace each other**, and
  what a shop does not say. Seals, adapters and sets that only name it are in a list of their
  own. Wrong about one? **Not the same** in its menu puts it on its own, and that stays (#317).
- **How your spending develops.** The Spending page has a column for every year, split in
  equipment, ingredients and everything else. Press a year to see only that year per category,
  supplier and country. **What a litre has cost so far** shares what you bought over what you
  brewed, or the ingredients only. **Prices of what you buy again** shows what the same thing
  cost each time, with a link to each order (#202).
- **How much priming sugar to add.** The packaging sheet suggests the amount for your volume,
  target, sugar and the beer's warmest temperature. A button puts it in the box; what you
  typed yourself stays (#249).
- **Say where you live, and see the shops that deliver to you.** Choose **Your country**
  in **Settings → User Preferences**. The shops that deliver there come first on the
  Suppliers page, and Make it mine compares those. Each shop has a **Delivers to** list.
- **Find shops.** The Suppliers page can read a public list of shops for your country, with
  what a parcel costs where that is known. Tick the ones you want. The list is by name,
  and has no products or product prices. It is not published yet: until then the page says
  it cannot be reached, and you add shops yourself. See [docs/shop-list.md](docs/shop-list.md).
- **Backup and restore.** **Settings → Backup** downloads everything as one file, and
  restores it on the same or another computer. You see what is in the file before
  anything changes, and you can undo a restore for 7 days. The keys for AI chat,
  YouTube and notifications are left out of the file. For administrators, on
  PostgreSQL. See [docs/backup.md](docs/backup.md).
- **An easier installation.** One file, `compose.yaml`, with nothing to fill in. Open
  HoppyBrew in the browser and choose your name and password there, or restore a backup
  from another computer. Where the welcome page cannot tell that you are at home, and always
  after the first hour, it asks for a code from the computer HoppyBrew runs on. An install
  you already have goes on as it is. See [docs/install.md](docs/install.md).
- **HoppyBrew on a Raspberry Pi**, and on other computers with a 64-bit ARM processor.
- **Look around first.** A new HoppyBrew can be filled with a made-up brewery, and emptied
  again with one click on the dashboard (#100).
- **A square for your phone.** **Getting started** shows HoppyBrew's address as a code for
  the phone's camera.
- **Receive a whole order at once.** **Receive all** on the order page takes every open line
  into stock with the ordered quantities. A line with no invoice price gets the shop's price,
  marked as an estimate, instead of 0. Lines can still be received one by one (#129).
- **Correct the time of a cider step.** **Change time** beside a recorded step moves its
  wait, its task and its mark on the timeline along (#109).
- **Brew again.** A finished batch has a **Brew again** button. It shows what you changed from
  the recipe last time, and the next batch starts from either: the recipe as it was, or a new
  recipe with the amounts you really used. The equipment, mash, water, fermentation and yeast
  settings come along. It replaces **Duplicate Batch** in the batch menu, which did not work
  (#184).
- **Flavour wheels for cider, wine and whisky**, next to the one for beer: 112 flavours in
  all, 26 of them new. A card says what the same flavour means in each drink: butter is a
  fault in beer and welcome in a chardonnay. Every drink has four steps to taste it. A
  batch of cider shows its flavours on the cider wheel. The Tasting Journal takes wine and
  whisky too, and opens the wheel of what you drink (#193).
- `SECRET_KEY` and `DATABASE_PASSWORD` can come from files, with `SECRET_KEY_FILE` and
  `DATABASE_PASSWORD_FILE`.

### Changed

- **HoppyBrew has a new address: [github.com/boroylab/hoppybrew](https://github.com/boroylab/hoppybrew).**
  The app image is `ghcr.io/boroylab/hoppybrew` from now on, and the shared recipes are read from
  `boroylab.github.io/recipes`. If you run HoppyBrew already, change the image in your compose
  file once: [how to](documents/guides/UPGRADE_AND_ROLLBACK.md#the-image-has-moved). Your data
  stays where it is.
- **Calmer batch cards.** The whole card opens the batch, so **View Details** is gone.
  Deleting moved into a menu behind three dots, which also has **Brew again**. A batch an
  import called "Batch" shows its recipe's name, and the search finds it by that name. The
  tiles above the list have one for **Archived**.
- **Plan a batch, instead of Brew.** The button on a recipe card made a batch at once, always
  as number 1. **Plan a batch** opens the form with the recipe filled in, the next number and
  your name, and the batch is made when you press **Create Batch**. It is in the menu of every
  recipe in the list, a button on the recipe's own page, and the next step after
  **Make it mine**, which called every batch "Batch 1".
- The recipe list no longer shows an average ABV.
- **No more buttons that appear under the mouse.** In the recipe list, the ingredients, the
  brew schedule and the fermentation chart they are always on screen. What you can press
  lights up when you point at it.
- **A calmer menu.** The line "Connected" at the bottom is gone: HoppyBrew still checks, and
  speaks up only when the server does not answer. The exact build moved from under the logo to
  **Settings → About**. **Support HoppyBrew** has its place at the bottom instead.

- **See what sets your profiles apart.** Fermentation, mash and water profiles are sorted by
  what they do to the beer, with a sentence that says why. Each has a small curve or, for
  water, two bars, so you can compare them at a glance, and the list says when two are the
  same or nearly so. A row opens the profile; **Edit** and **Delete** are in its menu.

- **Lost a phone?** **My account → Sign out my other devices** signs you out everywhere but
  where you are. A new password does the same, whether you change it or an administrator
  does. Scripts and Home Assistant that use your account then need to sign in again.

### Fixed

- **Make it mine took a pinch of salt for kilograms**: 0.15 g in a recipe scaled down became
  150 g in your version and on the shopping list.
- **How far a recipe is outside a style** was shown as a wrong percentage, always with a plus:
  a beer 0.5 % ABV below the style said "+50%". The style match now says "0.5 % below", under
  the figure instead of only when you point at it (#321).
- **"Mash complete" and the sparge reminder rang too early** when a mash step had no ramp time.
  Planning counted one degree a minute for the heating, brew day nothing. Both count it now;
  a ramp HoppyBrew learned, or one you typed, 0 too, still comes first (#322).
- **The packaging sheet says when no gravity was ever recorded**, so that you check whether
  fermentation has finished before you bottle or keg (#323).
- **A new recipe survives when the phone closes the app.** What you had typed is there when you
  open New Recipe again, for your account only. Leaving the page still drops it (#324).
- **Priming sugar for a beer that fermented under pressure.** Such a beer holds more CO2
  when you bottle it: at 20 °C and 1 bar about 1.7 volumes, not 0.9. The suggested sugar
  counted without the pressure, so 20 L meant for 2.4 volumes would have reached about 3.2.
  The packaging sheet and the Tools page now ask for the pressure, and the sheet fills it in
  from the readings or the fermentation plan. The warning about bursting bottles and the
  conditioning page count with it too. If you bottled a beer from under pressure and worked
  the sugar out with HoppyBrew, open the batch: the conditioning page shows what it comes to.
- **Home Assistant gets the batch's real phase.** The feed counted days from when the batch
  was added: each was "fermenting" after a day and "ready" after 28, also one that was not
  brewed yet. It now says what the batch page says, `active_batches` counts only batches
  still being made, and `planned_batches` is new.
- **The limit on wrong sign-ins counts better behind Docker.** A forwarding header is no longer
  believed from Docker's own gateway. If your reverse proxy runs on the Docker host itself, not
  in a container, name its address in `TRUSTED_PROXIES`; the log says which one.
- **Exported lists open safely in a spreadsheet.** A name that starts with `=`, `+`, `-` or `@`
  is written as text, not as a formula.
- **A hydrometer calibration can no longer bend the wrong way.** Where a curve through your points
  would fall in between, they get a straight line, and the page says so. It also says when the
  newest reading is outside your points (#262).
- **Calibrating with the newest reading takes one of this batch.** Right after a move to new wort
  the newest tilt was still the old beer's, and every reading of the new batch came out wrong.
  The page now says which reading it uses, and when it was taken.
- **A gravity you corrected by hand stays** when the stored readings are recalculated or put back
  to what the device sent. The page says how many were left alone.
- **Setting up an iSpindel shows what goes in which box.** Its page asks for the server's address,
  port and path one by one; HoppyBrew said to put the whole address in.
- **Readings from an iSpindel with GravityMon are stored.** They were refused for their chip id.
- **A pH typed for a fermenter no longer gets in its hydrometer's way.** A reading that came right
  after it was dropped, and a device that reports every hour was called quiet after one.
- **Completing or archiving a batch unassigns its hydrometers**, as packaging does. What they sent
  from the sink, or from the next beer, went on landing in the finished batch.
- **A replaced hydrometer no longer pulls the batch's attenuation down.** With the first one stopped
  at 20 % and the second at 78 %, the batch showed 49 %.
- **Renaming a device no longer puts it back on its old batch** when the page had been open since
  before it was moved.
- **The Home Assistant examples work.** The litres and the oldest batch always showed 0. A sensor
  now turns unavailable when its token has expired, instead of keeping an old figure.
- **Shop price lists from a Slovak, Czech or German Excel are read**, with semicolons between
  the fields and prices like `€12.50` or `1 234,50 Kč`. A price that cannot be read is
  reported with its row, and HoppyBrew's own product export can be imported again (#278).
- **A lower price in a newer price list counts.** 9.00 after 10.00 was taken for the same price
  without VAT, and 10.00 stayed (#270).
- **The price per kilo follows the price.** After a new price, or another pack size, a product
  kept its old price per gram, and estimates used it. A litre was shown as a kilo, a piece as
  1000 kg, and a sack of 25 kg as "25000 kg".
- **No price is made up for a currency without an exchange rate.** 100 lei counted as 100 €. The
  price is now shown as the shop writes it, and is left out of comparisons in euros.
- **All shops when you order for a batch.** Planning looked at the newest 1000 products only, so
  shops were missing without a word. It also compared koruna with euros as if they were the
  same, and suggested packs that are sold out or gone.
- **Make it mine no longer takes one thing for another.** Honey malt was bought as honey, and
  Cryo hops, hop extract, plants and mixed packs as the ordinary hop. Packs in pounds, ounces
  and dkg, and "3 x 100 g", are counted by what is in them.
- **The shopping list says how many items have no price.** Its totals counted them as free.
- **A price list in koruna is read in koruna.** 849 from a Czech shop was saved as 849 €, unless
  the list had a currency column. It now takes the currency beside the price, or the shop's
  own; one that cannot be told is reported and not guessed.
- **Nothing in a price list replaces something else.** Two sizes behind one web address ended up
  as one product with the last price. They are now told apart by name or sku, and one row that
  cannot be saved no longer stops the rest. The products page says which rows were not read,
  and a product that is in the list again counts as sold again.
- **The message about a quiet hydrometer is tried again** until it is sent, for example when the
  Wi-Fi was down with it (#215).
- **A reading with a time in the future no longer holds up the next ones** (#220).
- **Impossible hydrometer readings are no longer the current figure.** Gravity 0, 8.5 or 30.5,
  and -127 or 85 °C from a failed thermometer, are kept, but stay out of the chart, the
  attenuation, the ABV and the advice. The page says how many it leaves out, and when the
  numbers look like degrees Plato it suggests comparing the unit. A reading of the pH alone,
  or a batch without an OG, no longer reads as 0 % attenuation (#312).
- **A reading dated in the future does not count until then**, and before you save a date in
  the future or before the brew day, HoppyBrew asks whether it is right (#313).
- **After a restore the times of readings stay right** on a database that is not set to UTC (#272).
- **5,4 and 5.4 are the same number.** In a browser set to English a comma vanished from a
  number box, and 54 was used or saved. Every number box now reads both, whatever the
  browser's language; scrolling over a box no longer changes it, and a text that isn't a
  number is not taken (#257).
- **0 is a figure.** A reading of 0 °C, a boil time of 0 and a purchase that cost nothing
  are saved as such (#279).
- **Adding an ingredient keeps what you typed.** Notes and figures not saved yet stay in the
  recipe (#282). Emptying the boil time or the efficiency of a recipe empties it (#285).
- **Mash steps can be changed and deleted** on the profile's page, and a step is not saved
  without its temperature or time (#283).
- **An equipment profile can be edited in full**, with the same boxes as a new one (#287).
- A fermentation template starts the same every time you pick it (#286).
- **The right pitching temperature.** Brew day said "At pitching temp" at 25 °C for every
  yeast, and at -5 °C too. It now goes by what your yeast works at, or by the first step of
  the fermentation plan, and says when the wort is too cold. With neither known it gives a
  general figure and says so (#260).
- **No advice on impossible numbers.** A mash pH of 58 got 526 mL of lactic acid per 10 L,
  and an ABV from degrees Plato came out as 1246.88 %. The brew day and the calculators now
  ask you to check a number that cannot be right, and strike water never comes out above
  boiling. The acid advice says to add half, stir and measure again (#259).
- **Priming sugar after a cold crash.** The calculators asked for the beer's temperature, and a
  chilled beer then got too little sugar: 62 g instead of 117 g for 20 L. They now ask for the
  warmest temperature since fermentation ended (#263).
- **A warning before you package a beer that has not finished.** The packaging sheet says so
  when the gravity is still falling, or stands clearly above what was expected, and when the
  priming sugar makes more CO2 than ordinary bottles are made for. You can still save (#248).
- **Water Adjust asked for ten times too much salt.** For the numbers it opens with it said
  28.67 g of gypsum; the right amount is 2.87 g, and all other salts were ten times too high
  as well. The water it shows was right. The calcium chloride it means is the dihydrate, and it
  now says so (#221).
- **Planning no longer invents figures.** A recipe without an OG, FG, ABV, IBU or colour was
  planned with those of an IPA, compared with a style and given a number of yeast packs. It
  now shows a dash, and compares and counts nothing. The yeast calculator on the recipe page
  no longer starts from 1.050 either (#229).
- **Mash water only for what is mashed.** Planning counted sugar, extract and what goes in
  after the boil as grain, so 2 kg of sugar asked for 5 L too much mash water and 2 L too much
  in all, and a batch without malt was planned with 5 kg. The mash pH on brew day leaves them
  out as well (#230).
- **Additions keep their unit.** 6.5 ml of lactic acid was "6.5g" on planning and "6.5" on
  brew day, and one tablet was "1g". Planning, brew day, the shopping list and the list of
  what to take from stock now say the unit of the recipe, also after the batch is scaled or
  the amount is changed. An addition that lost its unit earlier shows the number alone (#227).
- **Every hop on brew day when it goes in.** A mash hop is listed and ticked with the mash,
  not at a minute of the boil, and a first wort hop before the boil, in planning too; neither
  rings an alarm during the boil any more (#233). A boil hop, spice or salt without a time was
  left out without a word: it is now at the top as "no time given", and the recipe asks for
  the time of a boil hop (#246).
- **Prices in koruna and forint on the shopping list.** A product for 849 Kč was added as
  849 €. The list now counts it in euros at the day's rate of the European Central Bank, and
  shows the shop's own price beside it.
- **One row per water.** Every recipe imported from Brewfather brought its own copy of the
  same water, so Water Profiles filled up with rows called "Default". An import now uses the
  water that is there, and the update joins the copies you have: every recipe and batch keeps
  its water. The recipe page shows the water that came with the recipe, and a new batch
  starts with the recipe's target water.
- **BeerXML: weighed yeast and small additions.** They came in a thousand times too small,
  and went out a thousand times too large for other brewing programs. Files made by an
  older HoppyBrew are still read correctly where they can be told apart (#153).
- **BeerXML: small additions that are liquid** are now read and written in litres, as the
  format says. 4 ml of lactic acid came in as 0.004 ml, and went out as 4 litres (#165).
- **BeerXML: the temperature of the third fermentation stage** is kept (#167).
- **BeerXML: dry hop times.** The format counts minutes and HoppyBrew days: a dry hop of 3
  days came in as 4320 days and went out as 3 minutes. Recipes imported before are read as
  the days they mean, and so are files made by an older HoppyBrew (#222).
- **A dry hop of 5 days no longer reads "5 min"** on the recipe page, in the brew day's
  ingredients and in Brew again. The dry hops come last on the recipe page (#223).
- **BeerXML: figures with decimals or a unit**, such as "60.0000000", "1.056 SG", "5.6 %" or
  "5,6", are read instead of left empty. The import says what it could not read, and a file
  with another program's stock ("0.0 oz") is no longer refused (#224).
- **Brewfather import: small additions keep their unit.** 4 g of gypsum came in as 4 ml.
  Recipes you have already imported are not changed; the numbers in them are right, only
  the unit is wrong (#166).
- **Brewfather import: mash temperatures keep their decimals.** 66.7 °C came in as 66 °C.
  Mash profiles you have already imported stay as they are until you correct them (#232).
- **The final ABV follows a corrected OG or FG** when HoppyBrew worked it out, and also the
  steps and additions that finish a cider. An ABV you typed or imported stays as it is (#225).
- Scaling a recipe keeps the unit of an addition counted in pieces or teaspoons.
- **An iSpindel moved to another batch:** its first reading there is stored, also when it
  comes soon after the last one of the batch before (#169).
- Backup: a full disk no longer throws away the file you sent; **Check the file again** goes
  on with it (#170). A backup can be downloaded for an hour, also after making another (#171).
- **A backup can always be restored, whatever else is in the uploads folder.** A hidden file,
  such as the `.DS_Store` a Mac leaves behind, made the backup "damaged or incomplete" when it
  was needed, and a file dated before 1980 stopped it from being made. When a file cannot be
  read, the page now names it instead of blaming a full disk.
- **After a restore, purchases in another currency get their cost in euros** at once, no longer
  only after the next restart. Nor does a shop's price update that was running when the backup
  was made look as if it still is.
- **Before a restore the window says what else changes.** When you have changed your password
  since the backup, that you sign in with the one from then. When you have restored before,
  that the copy for undoing that goes away.
- **The guide for backups on the server was wrong.** Its way to restore a dump put old rows
  between the new ones, or did nothing, and its scripts left the uploads out. The
  [new guide](documents/BACKUP_RESTORE_GUIDE.md) checks each backup and puts the present
  database aside first; so does [going back a version](documents/guides/UPGRADE_AND_ROLLBACK.md).
- Fermentation readings: moving one onto the time of another says so, instead of an error
  (#172), and hiding a time window works when only one of its times names a time zone (#173).
- Removing a calibration also removes the gravity of readings that had none of their own (#174).
- Packaging: **Not carbonated** clears the suggested ready date (#175).
- Slovak and Czech: a missing space after some links.
- A product you unlink counts as unlinked everywhere, and **Match All** leaves a product
  alone that you linked yourself (#150).
- **Undo a restore** is no longer refused for disk space it does not need (#156).
- AI chat with a local or other provider: tool calls no longer run into each other when the
  server sends several at once without numbering them (#155).
- With a keyboard or a screen reader: the phone menu takes the focus, closes on Escape and
  gives the focus back (#160), buttons with only an icon have a name (#162), and buttons that
  wait for the mouse show when they have the focus (#163). The page says which language it is
  in (#161).
- On a phone or tablet, the buttons on a recipe and on a task in the brew schedule show.
  They waited for a mouse (#163).
- For programs that use the API: `/recipes/hops`, `/recipes/miscs`, `/recipes/yeasts` and
  `/recipes/fermentables` answer again (#151), and a negative page size or offset in the
  stock lists is refused (#148).
- **Stock is counted in one unit.** 500 g bought of a malt counted in kg added 500 kg; it
  now adds 0.5 kg, with the price converted too. A unit that cannot be converted, such as
  ml for a malt, is refused with a clear message (#177).
- An amount bought, used or received must be above zero. A minus sign was dropped without a
  word (#178).
- **The water suggested for a Dark Lager** is that for dark beers and not for pale lagers.
  Amber lagers and Extra Special Bitter get the right one too (#179).
- **A task keeps what you typed when it cannot be saved.** The window closed and the changes
  were gone (#176).
- A fermentation profile needs a name, and spaces around it are removed (#180).
- A copy of a shared recipe with another boil size, carbonation or method counts as your own
  version, so you can share it (#181).
- A dry hop timed in minutes in a shared recipe became as many days (#182).
- **Settings keep your last choice** when you change two quickly (#186), or change one while
  the page is still loading (#187).
- Dashboard: a fermentation step without a ramp has its own temperature target from its first
  moment (#188).
- Renaming an order says so when a file of the same name is in the way, instead of an error
  (#189).
- **Bottles: the carbonation follows the sugar you recorded**, not the target. 300 g in 19 L
  comes to 5 volumes of CO2, and the Conditioning page says so with a warning instead of
  "carbonated". Too little sugar shows as too little (#258).
- **A brew-day step made while the connection drops is saved.** What you tick, start or
  type stays on the device, also when you close the page, and goes to HoppyBrew when the
  connection is back. Until then the brew day says what is not saved yet (#211).
- **Two devices on the same brew day** no longer undo each other. Each saves only what was
  changed on it, and shows what the other one did within half a minute. If both changed the
  same figure, you see both and choose (#212).
- **Saving from an old page no longer undoes newer figures.** The sheets for packaging, brew
  volumes and conditioning, and the carbonation guide, save only what you changed. If
  another device changed the same figure or the kegs in the meantime, you see the newer
  one first and save again if yours is right (#235).
- **Changing one setting leaves the others alone.** A page that was left open sent all its
  settings, and an old country, currency or unit came back. A page also picks up what was
  changed on another device when you return to it (#284).
- **Two devices planning the same batch** no longer undo each other either. The planning page
  shows what the other one changed. When both wrote a note you see the two and choose. An
  amount typed while the batch was scaled elsewhere, or changed there too, is asked about, and
  an old planning page no longer changes a brew that has started (#307).
- **Looking on with a viewer account.** Ticks and timers on brew day looked saved and were gone
  after a reload. The batch page now says "You can look, but not change", and the boxes,
  timers and buttons of brew day and planning are off (#309).
- **Water that stays behind in the mash tun counts.** An equipment profile has a box for it, and
  planning adds those litres. The Water card and brew day say how many. On an all-in-one kettle
  with a malt pipe it is usually 0. Once your brew days have measured the loss in the mash, it
  is in that figure already and is not added again. The old **Lauter Deadspace** is kept but
  not counted, because on many kettles that water reaches the boil. The equipment page says so
  where a profile has one. A BeerXML file fills in the new box (#310).
- **An equipment profile no longer asks for what nothing uses:** top-up water, top-up kettle,
  hop utilization and "Calculate boil volume". What you typed before stays stored (#310).
- **One efficiency for one pot.** Its card, the list you choose it from and planning show the
  same figure: measured on your brew days, or else the profile's own. When it is not known
  they say so, where they made one up before (#310).
- **A change you cancel in Edit Batch Details is gone.** It stayed in the window, and the
  next Save applied it: a batch could double its size when you only changed the name. The
  image of a recipe did the same (#236).
- **The brew date stays as you typed it.** It moved by an hour (two in summer) each time it
  was changed, late in the evening to the next day (#239).
- **The recipe as brewed follows the batch.** A batch put back to planning, changed and
  started again kept the amounts of the first start once its ingredients had been taken from
  stock, and a spice or a salt added after brew day was missing. Brew again and Share now
  have them too (#237).
- **Deleting a batch asks about its ingredients.** What was taken from stock for it stayed
  out without a word. The question now lists it, and you choose: put it back or leave it
  used (#238).
- **Looking back at an earlier step of a batch no longer moves it back.** The buttons for the
  next step are only there while the batch is at that step. To move a batch back, choose **Go
  back to …** in its menu; it asks first (#247).
- **The brew date is the day you brew.** Starting a batch on another day than planned makes
  that day the brew date, and says so; one press keeps the planned one. When the brew day
  moves, HoppyBrew offers to move the open tasks counted from it. Tasks that are done, or that
  you dated yourself, stay (#240).
- **A corrected date takes the dates counted from it along.** Correcting the packaging date
  moves the start of conditioning and the suggested ready date, and correcting when the yeast
  was pitched moves the start of fermentation. A date you typed yourself stays (#243).
- **The steps at the top of a batch say when the yeast went in.** After "Pitched at" was
  corrected to 5 December they still said "Fermentation 26 Dec" and "1 day in phase", the day
  the button was pressed. They now follow the correction, on the batch cards and the timeline
  too, and stay in order for a brew you enter afterwards (#315).
- **The dashboard and the yearly record say the same litres.** Both count what was packaged,
  else what went into the fermenter, else the planned size, for the year and for each month.
  The dashboard added up the planned sizes (#244).
- **The style bars tell the truth.** The mark for ABV, bitterness or OG and the band of the
  style are on one scale, so a beer inside its style is shown inside it, and the colour mark
  sits on the colour of the beer (#251).
- **Deleting a profile names the batches that use it.** The question before a fermentation,
  mash, water or equipment profile is deleted says which batches are left without it, the ones
  still going first (#245).
- **A purchase in another currency counts in euros.** 10 kg at 50 CZK added 500 € to the value
  of your stock; it now adds its euros, and shows what you paid beside them. Purchases you
  already have are corrected with the European Central Bank's rate of the day you bought them.
  That needs the internet once; until then they show what you paid, and count as having no
  price (#269).
- Two additions of one ingredient share what is in stock: with 100 g of a hop and two additions of 60 g, the second is shown 20 g short. A yeast in grams is no longer compared with a number of packs (#268).
- After a Brewfather import, your stock is what Brewfather says is on the shelf. The ingredients of the imported batches were taken out a second time, so 5 kg of malt and one brew of 5 kg came out as 0 kg. Imports you already made are not changed (#266).
- Pressing a save button twice saves once: a purchase, a use or a correction of stock, a fermentation reading, a new batch, and adding, ordering, shipping or receiving on the shopping list and in an order. When a batch cannot be created, the page now says why (#281).
- Edit Order adds your note after the notes a line already has, and an emptied tracking number, delivery date or supplier is really emptied. Lines you did not change keep what they had (#267).
- When less arrives than you ordered, HoppyBrew asks about the rest: still to come, or not coming and paid for or not. What is still to come stays open on the same order, with its part of the price. An ordered line can also be received by itself on the order page, before it is marked shipped (#271).
- A price that already includes VAT no longer gets it a second time. On the shopping list and in the cost boxes, prices are with VAT, and the part without it is worked out: with 23 %, 24.60 stays 24.60 and is 20.00 without VAT. The boxes say so, and the cost of a line you have ordered can be corrected until you receive it. Orders you saved before are not changed (#226).
- An amount changed after it was taken from stock no longer leaves the stock wrong in silence. "Stock for this batch" says "4.8 of 7.2 kg taken" and offers to take 2.4 kg more, or to put back what is too much (#242).
- "Expiring soon" lists what is still on the shelf. An item that is used up is no longer in it, the older bag counts as used first, and what is past its date stays in sight: first in the list and marked "expired" (#277).
- Manage Inventory shows every item. It stopped at 100 without saying so, and as the list is sorted by kind, the yeast went missing first (#273).
- **A Brewfather import takes what you measured, also for a beer still fermenting.** Its OG,
  pre-boil gravity and volumes stayed behind; only the packaging waits until it is packaged. A
  volume equal to the recipe's own is left out, because Brewfather can fill that in by itself.
  A new batch in a later export belongs to the recipe that is here already, a step of 3.5 days
  stays 3.5 days, and figures with a decimal comma are read (#275).
- **A BeerXML recipe comes with its water, style and equipment.** They were dropped without a
  word. A profile you already have is used, never copied. A recipe has no mash of its own, so the
  mash goes to your mash profiles, and the import says under which name. Whatever has no place,
  such as the brewing date, is named after the import. An exported file has all of these too,
  with the mash of the batch, and "not fermentable" and "not in the total" on a malt survive a
  round trip (#276).
- On a phone the recipe list, the shopping list and the hops and fermentables of a batch's planning no longer run off the screen: each row stacks, so its menu and buttons are in view without scrolling sideways. (#256)
- A photo on a recipe no longer makes every list of recipes slow. It is made smaller and kept as a file, without the place where it was taken, and lists load only a small picture of it. Photos that were there already are moved the same way after the update, and so are those of an older backup you restore. (#214)
- **The calendar and the timeline show no made-up days.** Every batch got a dry hop on day 5,
  a cold crash on day 14 and a beer that was ready on day 30. They, the exported calendar file
  and **Next up** on the dashboard now show what you recorded, then your own tasks, then what
  the fermentation profile or the recipe says, marked **Estimate**. A dry hop is only there
  when there is one, on its own day, and a finished batch has nothing to come. West of
  Greenwich the exported file is no longer a day early (#241).
- **A ready date you left empty stays empty.** Opening the packaging sheet of a packaged beer
  again put a suggested date in it, and the next Save stored it (#285).
- **Forms say what is wrong, in plain words.** A refused form used to answer like a programmer
  ("Input should be greater than or equal to 0.9") or only that saving had failed. It now says
  "Write the gravity like 1.050." or "The largest value here is 14.", and a batch that could
  not be made says why. In the box for a gravity, 1050 is understood as 1.050 (#252).
- **An empty reading is no longer saved.** Add Reading asks for at least one figure or a note,
  and what is wrong stands beside its box, with everything you typed still there (#252).
- **A half-written recipe is not lost when you tap another page.** HoppyBrew asks first, and
  the browser asks before the tab is closed. The same for a mash, fermentation, water or
  equipment profile, an ingredient, and the stock forms. Adding a step to a fermentation
  profile no longer throws away a new name you had not saved yet (#253).
- **Brew-day alarms reach a phone that is locked.** HoppyBrew itself now sends "Mash complete",
  the sparge water, the boil additions and "Boil complete" to your phone (**Settings →
  Notifications**), also when the brew-day page is closed and after HoppyBrew was restarted.
  Each comes once, and one that comes late says how late. While a timer runs, the page also
  keeps the screen on, which browsers allow over https (#213).
- **An update of HoppyBrew no longer leaves "Refresh styles" blocked.** A refresh, a shop's price
  update or a video sync that was cut off by a restart now says so and can be started again
  (#218).
- **Prices in another currency no longer wait for the internet.** The shopping list and Make it
  mine open at once with the last known exchange rates, and newer ones are fetched meanwhile.
  Receiving an order waits two seconds at most. The rates survive a restart; before, HoppyBrew
  could fall back to those of December 2024 (#219).
- **HoppyBrew says what needs https.** Installing it as an app and using it without a connection
  only work at an https address. The square for the phone's camera and the Tasting Journal now
  say so, and the [installation guide](docs/install.md#the-app-on-your-phone) has an easy way
  to get one at home (#216). The [reverse proxy guide](docs/deployment/reverse-proxy.md) fits
  `compose.yaml` too (#217).
- Saving or importing a reference no longer waits for the other site. HoppyBrew asked each saved
  site for its icon first, up to two seconds a try, and no page has shown those icons for a while.
- The API refuses a fermentation reading with no figure and no note, as the page does. What an
  iSpindel sends is kept as before.
- The log no longer fills the disk: `compose.yaml` and the other compose files keep the last
  30 MB for the app and as much for the database. This comes with the new file, not with the new
  version of the app.
- "Seed Defaults" on a batch's Brew Schedule is called **Add the usual tasks**. It adds only those
  that are not on the list; pressed twice, it added every task twice.
- **The water figures you type in planning are saved with the batch**, and brew day shows the
  mash and sparge water. Only what you typed is kept; the rest is still worked out from the
  grain, the size and the equipment, also while you type another size. When the size changes
  later, the card says for which size you typed the litres (#280).
- **A batch without a size is no longer planned with 23 L.** The mash water is worked out from
  the grain, and the rest is a dash until you enter a size.
- **No yeast count for a batch without a size.** Planning counted cells and packs for 20 L.
- **Water Adjust says which targets it does not reach.** Salts only add, so with the numbers it
  opens with bicarbonate stays at 80 for a target of 40, and nothing said so. Such a figure is
  now marked, with what helps: dilute, use an acid, ask for something else or accept it. One
  within 10 % or 5 ppm only shows its target. A mash pH outside the range is no longer green
  (#264).
- **The predicted mash pH counts the water you mash with.** Brew day assumed 3 L per kg of malt
  whatever you planned, so a full-volume mash at 6.6 L per kg in hard water read 5.87 instead
  of 6.02. It now takes the planned mash water, says how much that is per kg, and shows what
  else the estimate leans on. Slovak and Czech malt names (kyslý and kyselý, pražený,
  čokoládový, mníchovský and more) are understood (#265).
- **The brew-day checklist fits any brewery.** It spoke of reverse osmosis water collected
  yesterday, Campden, a controller and a grain basket. The ticks of batches under way are kept.
- **A mash step without a time is shown as such on brew day.** It counted as 0 minutes, so the
  total was too short and "Mash complete" could ring early. With a time missing, brew day says
  there is no alarm for the end of the mash, and without a mash profile it names no total.
- **Water Adjust says its calcium chloride is the dry salt.** Shops also sell it as a liquid,
  which is weaker, and the grams were easy to take for that.
- **Settings offers only what it can do.** You could choose Plato, gallons, pounds, a unit system
  and a currency, and nothing changed. They are gone until they work wherever a figure is shown.
  Fahrenheit says where it is used, and Conditioning no longer mixes the two in one range
  ("18–71.6 °F") (#228).
- **Stock is counted in what it comes in.** An item made from a shop's product counts a hydrometer
  or crown caps in pieces and lactic acid in millilitres, not everything in grams. **Edit item**
  changes the unit: 5000 g becomes 5 kg, and for grams to pieces it asks how many one is. A purchase
  entered wrong can be corrected or removed from the item's history (#274).
- **Planning asks about stock under a slightly other name.** "Pale Malt" was missing beside a bag
  of "Pale malt 1 kg". Planning now says **Maybe the same**, with how much there is, and **Use this
  stock** counts it for that batch; **Not this one** takes it back. Nothing is taken from stock on
  a guess, and Make it mine compares names the same way (#250).
- **1400 ml of syrup is no longer 1400 kg on hand.** Stock counted in another unit than the recipe
  shows its own amount in planning, and you are asked to check it (#250).
- A stock item that a batch used is no longer deleted with that use and its cost. The page
  names the batch, and a used-up item has **Take off the list** in its three dots instead: its
  history stays, and it comes back by itself when you buy more. **Show items taken off the
  list** finds it.
- The list of stock transactions "to" a day (`GET /inventory/transactions?to_date=...`)
  includes that day. It ended at the midnight the day starts with.
- Record Purchase opens with your reorder quantity, or with an empty box when the item has
  none. It was 1000 of whatever the item is counted in, so 1000 kg of malt.
- A refund or discount line typed as a plain amount, 12.00 and not -12.00, is money back in
  Spending and in the totals of your orders. It was added to what you spent.
- A price typed wrong on an order can be put right after the goods arrived: **Correct price** on
  the order and on the item. Orders and Spending change, and the cost of your stock with them
  when it was the same.
- A stock count no longer puts back what was brewed with while you were counting. If the stock of
  something you counted has changed since, the page names it and asks you to count it again.
- A price you type when an order line without one arrives is counted in Spending, too. When what
  you type differs from the order's price, the form says so.
- Correcting the day of a purchase in another currency uses that day's exchange rate.
- More taken from stock than there was no longer lowers the value of your other stock.
- The list of batches shows a batch's new status at once after you change it on its page. It kept
  the old one until the list was loaded again.
- **Two people at once.** When two batches take the last of a hop, the second is told that it
  was more than there was. An order line that is received cannot be cancelled or deleted at the
  same moment, and two lines of one product make one stock item, not two. An amount on a batch,
  or a stock you adjust, that somebody else changed after you opened it is not overwritten: you
  see the new amount first.
- **Refusals and warnings in Slovak and Czech.** About 220 sentences that HoppyBrew answers with
  were still in English: when something cannot be saved, about orders and stock, cider warnings,
  the AI chat, shared recipes, videos and devices.
- **A viewer sees no button that then fails.** Somebody who may only read had the buttons to
  add, edit and delete on inventory, orders, suppliers, products, profiles, references and
  beer styles, and each press was refused. An order did not open for them at all; it does now.
- The buttons in the rows of the shopping list say what they do: Mark as Ordered, Mark as
  Shipped, Receive Order. They were an arrow, a truck and a tick.
- Money is written one way on every page: €20.70 in English, 20,70 € in Slovak and
  Czech. Orders, the shopping list and Spending wrote 20,70 € in English too.
- Two additions of the same hop in the planning of a batch share what is on order. With 100
  g on order and two of 60 g, both said Incoming; the second is 20 g short now. It is the same
  for malts and other ingredients.
- What is on order is counted in its own unit in the planning of a batch: 2 packs of 100 g
  are 200 g, not 2 g. A pack of an unknown size is shown as "1 pkg", with Check beside it.
- **One yeast calculation everywhere.** The recipe, the batch, the Tools page and
  **Make it mine** each had their own, and could ask for half of what is needed. They now ask
  the same one, starting from the recipe's own yeast: a lager gets twice as much as an ale,
  dry yeast is said in grams and sachets, liquid yeast in packs or one pack and a starter. For
  20 L of lager at 1.050 that is 21.4 g of dry yeast, however much the recipe says (#261).
- **A recipe and Make it mine work out the beer in the same way.** For a malt that does not say
  how much sugar it gives, the recipe counted nothing and **Make it mine** the usual amount for
  that malt, so one recipe had two strengths. Where a recipe says a figure of its own, typed or
  imported, **Make it mine** now names it beside the ones it works out (#254).
- **Scaling a batch no longer spoils small hop additions.** Hops were rounded to whole grams each
  time: 7 g of a 20 L batch became 2 g at 5 L instead of 1.75 g, and 8 g back at 20 L. The
  batch now keeps the exact amount and shows it to 0.1 g, and scaling back gives the recipe's
  own amounts. A hop amount can be typed as 7.5 g too (#231).
- The IBU calculator asks for the form of the hop. Pellets give 10 % more bitterness, which the
  hop schedule and the recipes counted and this calculator did not.
- The hop schedule asks when a hop goes in, as a recipe does. It had a type instead, and counted
  a hop marked **Aroma** as boiled: 30 g of 12 % pellets standing for 20 minutes after the boil
  give about 6 IBU, not 28.
- On brew day a hop marked **Flameout** is listed for the whirlpool instead of the boil. A
  BeerXML file calls a hop added after the boil **Aroma**, the format's own word, where it said
  Whirlpool, which other programs do not know.
- Changing a hop from **Boil** to **Dry Hop** in a recipe no longer turns 60 minutes into 60
  days: the time starts empty, and is back when you change your mind.
- The alcohol calculator shows no figure for a final gravity above the original, where it kept
  the one from before.
- For a yeast that only says its lowest temperature, brew day no longer calls colder wort fine.
- A **Wheatwine** is no longer taken for a wheat beer, which asked for 3.5 volumes of CO2, far
  too much for its bottles, and a **Fruit Beer with Spice** not for a witbier when the water is
  compared. A style without a highest or lowest limit no longer marks every recipe as outside.
- A recipe with rice hulls can be shared, and gets an estimated OG. They give no sugar, which
  was read as "not known".
- The Brewfather import reads the time of an addition given in days: oak for 7 days came in as
  7 minutes. A time that long is shown in days.
- **Liquid yeast ages the same everywhere.** The viability of a yeast in stock, which programs
  read from the API, lost 3 % a month and the yeast calculator 20 %. Both now say 20 %: a pack
  two months old has 60 % of its cells left, not 94 %. Dry yeast stays at 0.5 %.
- **A style that gives one limit only is compared too.** For a style of "8 % and up" the ABV was
  left out: a beer of 5 % fitted as well as one of 9 %. The style match, the style picker and the
  bars on planning now use the limit there is.
- The yeast calculator on a recipe without a batch size no longer counts for 20 L. The box is
  empty and it asks for the size.
- **The water plan says when it assumes an hour of boil.** A recipe without a boil time was
  counted with 60 min in silence. A recipe with a boil time of 0 is planned without a boil: for
  20 L from 4 kg of malt 25 L of water, not 27.3 L, and no alarm for the end of the boil.
- **"Mash complete" waits for the ramps.** The mash timer runs on while the kettle heats from one
  step to the next, but the alarm counted the rests only. With 80 min of rests and 28.5 min of
  heating it now comes after 109 min and not after 80, on the page and on the phone. The sparge
  water alarm already counted that way.
- Planning lists a mash step without a time as "no time", and has no total then. It left the step
  out, so 60 min and a mash-out nobody timed read "Total: 60 min". The total is the one of brew
  day now.
- Brew day says "no amount" for an addition that has none, in the list and in its alarm. The
  whirlpool list names flameout too when it is empty, and no longer sends you to planning to
  set the use of a hop, which cannot be done there.
- A keg that is already above its carbonation target no longer shows a date when it is ready: the
  conditioning page says it is above the target. Changing the list of kegs now also updates the
  estimate at once.
- "Move to conditioning" now asks first when the gravity is still falling, is clearly above the FG
  expected, or was never recorded: bottles can burst when the yeast is not done. You can still move
  the batch.
- An exported BeerXML file names an additive's type and moment in the words other programs know: a
  yeast nutrient is "Other" and a whirlpool addition is "Boil". HoppyBrew still reads its own words
  back.
- A cider that was stabilised and then primed no longer shows a rising carbonation curve: the
  conditioning page says that its yeast leaves the priming sugar alone.
- The packaging sheet warns about too much priming sugar also while the warmest temperature is
  empty. It says which temperature it counted with: the fermentation's own, or 20 °C.
- Emptying the box "Sparge water needs ... min to heat" on brew day now switches the reminder off
  for good, on the page and on the phone. It used to come back as 45.
- A recipe with a boil time of 0 has no boil schedule in planning and no boil to start on brew day,
  and neither the page nor the phone rings for one.
- A reading without a gravity no longer turns the attenuation and ABV on the fermentation page into
  0 %: the figure stays the one of the last gravity.
- Slovak and Czech: amounts, litres and temperatures on planning, brew day and Water Adjust are
  written with a decimal comma ("18,4 L"), and the water salts have their own names.
- Conditioning: bottles are told to stand warm, with a day to test one, only when priming sugar
  carbonates them. A cider that can ferment again is told to keep its bottles cold, and the
  warning stays on the finished batch.
- Slovak and Czech: the warnings about a sweetened cider that can ferment again, and about priming
  a stabilised one, are translated.
- Mash templates: "Hochkurz - Dry/Crisp" has its first rest at 63 °C, the one that makes the beer
  dry. A profile made from the old template says on its page what is missing; it is not changed.
- **Questions that say what happens.** Before something is deleted, HoppyBrew asks in its
  own window and in your language, with buttons such as **Delete recipe** and **Keep it**. It
  was the browser's box with **OK**.
- **What you typed in a window stays.** A tap beside it, Escape or the cross threw a
  half-filled form away. HoppyBrew now asks first, and also before Back or a reload. In a
  tasting the flavours you picked count too (#314).
- The calendar, the timeline and the exported calendar file call the first day of a cider
  its **Must day**, not Brew Day.
- **My account:** Enter saves, and a password manager offers to keep the new password.
- In dark mode the icon of a date box and the scrollbars are no longer dark on dark, and a
  few emoji became icons.
- **The photo of a recipe opens large** when you press it. An uploaded photo no longer shows
  its address on the server in the **Image URL** box, and removing it asks first.
- **Long lists fit a phone.** Batches, suppliers, stock items, products, beer styles and
  references show each entry as a block with its figures named and its buttons below. Before,
  the last columns and the buttons were only there after pushing the table sideways.
- **Brew day keeps the figures you typed.** **Start Fermentation**, and **Must is ready**
  for a cider, save what is still in the boxes; a figure that is not valid is asked about.
  Closing a step keeps it, and leaving the page asks first (#306).
- **Planning follows the malt you change.** With other amounts of malt, hops or yeast in the
  planning of a batch, OG, FG, ABV, IBU and colour are worked out again at once, the yeast is
  counted for the new OG, and brew day keeps them with the recipe as brewed. In a 20 L batch
  made 7 kg instead of 4.5, the OG stayed at that of 4.5 kg. A figure you typed or imported
  stays, and the page says what the ingredients give now (#298).
- **Make it mine counts liquid yeast like the other pages.** 20 L of lager at 1.058 with a liquid
  yeast was 24 g on the page, 1 pack in your version and 3 on the shopping list. It is 5 packs
  everywhere now, with "or 1 pack and a starter of 3.3 L" beside it. Liquid yeast from a shop
  was one pack for 25 L, whatever the strength (#299).
- **A decimal comma works in the amount boxes of planning.** 18,5 g of a hop went back to the old
  amount without a word. It is saved now, and so are the malt box and its "on order" box (#301).
- **An addition to the fermenter is timed in days.** Seven days of vanilla became "Secondary 7 min".
  The box asks for days now, in the recipe, in planning and for the additives of a cider, and
  BeerXML files say the same. A 7 you saved before may be either, so it still reads "7 min":
  open it and choose days if that is what you meant (#316).
- **An addition has the same amount on every page.** 3.4 ml of acid was "3 ml" on the recipe, and
  0.25 g was "0.3 g". One without a unit was "5 ml" there and became grams when you changed the
  number; it is "5" everywhere now, and stays so through a BeerXML file (#302).
- **Back on the phone no longer makes a second drink in the Tasting Journal.** Who changed a
  drink and pressed Back at once found the drink as it was, and a new one beside it with the
  change.
- **A drink in the Tasting Journal closes again after the phone was full.** Once there was room
  the drink was saved, but the page went on saying that it was not, and Done did nothing.
- **Done in the Tasting Journal says what it cannot keep.** A rating of 8.5, or flavours and a
  rating of a drink without a name, a comment or a photo, were gone without a word. Now Done
  first says what is missing, and closes when it is pressed again.
- **The Tasting Journal says when the server could not store a drink.** With a full disk on the
  server it said "No connection". Each new try also left a piece of the photo on that disk.
- **The Tasting Journal shows each day once, also in America.** There a drink that was given a
  day by hand could stand between two drinks of the day before, under a date of its own.
- **A drink of several photos keeps its date, place and trip on a full phone.** They were lost
  when the first photo did not fit and the next one did.
- **The hardness of a recipe's water was far too low.** With 100 ppm of calcium and 15 of
  magnesium the recipe page said 138 ppm; it is 311 ppm as CaCO₃, as on Water Adjust. And one
  water has one character: Water Profiles could group it under "Dry and crisp" and call it
  "Balanced" when you opened it.
- **Lactose stays in the beer.** Its sugar was counted as fermented, so a milk stout was planned
  too dry and too strong: with 500 g in 20 L 6.6 % and FG 1.017 instead of 5.7 % and 1.024.
  A recipe that has these figures gets the right ones when you change its malt, yeast or size.
- **The dose of sulphite and sorbate follows the litres.** When a cider's volume was measured with
  the step open, the suggested grams stayed those for the planned litres: twice too much for
  10 L instead of 20. What you typed yourself stays.
- **The calculators answer only what can be answered.** Water Adjust said "NaN mg/L" for 0 L and
  negative grams for a negative number, and colour and IBU kept the figure of the entry before.
  The same gravity twice is 0 % alcohol, and a dilution to a higher gravity says that water
  cannot do that, instead of "0.0 L".
- **The Hop Schedule drops its IBU when you change a box.** The old total stayed beside the new
  amounts until you calculated again.
- **Priming sugar for one bottle has tenths of a gram** on the Tools page too: 1.9 g, not 2.
- **BeerXML import: letters like ö, å and ž come in right** from a file in an older encoding,
  where they became question marks for good. A file that is cut short or damaged is refused;
  before, the recipes in it came in with parts missing.
- BeerXML import: an impossible figure, such as -30 g of hops or an OG of 46, is left empty and
  named after the import. Several recipes without a name can be imported.
- **Yeast given in litres is no longer read as packs.** 125 ml of liquid yeast came in as 0.125
  and was shown as 0.13 g. Now the amount is left empty, and the import asks you to fill in the
  packs. On a recipe, an amount nobody gave is a dash, not "1 pkg" or "1 item", and 0.5 ml is
  no longer shown as 1 ml.
- **A damaged Brewfather export can no longer make the recipe list fail.** One ingredient
  without a name was enough. A file that cannot be read says so, and nothing of it is saved.
- A recipe with text pasted from a word processor in its notes can be exported as BeerXML.
- Sharing a recipe keeps the unit of an addition: an imported tablet went out as 1 ml, and 2
  teaspoons as 2 pieces.
- **Exported lists open right in a Slovak or Czech spreadsheet**, with the language set to one
  of these: each value in its own column, and 4,5 % no longer the fourth of May. The import of
  styles reads such a file too; it read 5,6 as 5.
- **Signing in takes your name as a phone writes it.** `Ann` or `ann` with a space behind it
  was a wrong name for the account `ann`, and five tries closed the account for 15 minutes.
  Two accounts whose names differ only in capital letters can no longer be made, nor one with
  an empty name. A name or password that is too long says so, instead of an error.
- **Signed out while you were typing? Your text stays.** When a sign-in had ended, saving failed
  and the only way on was to leave the page and lose what you typed. HoppyBrew now asks for your
  password on top of the page. From any other page you come back to it after signing in.
- **Two people can edit one recipe.** Saving the recipe's form also wrote back the boxes you had
  not touched, over what somebody else had saved meanwhile. Now only your changes are saved, and
  if you both changed the same box, HoppyBrew says so before anything is replaced.
- An account that is deactivated, or made a viewer, gets no more brew day and hydrometer
  notifications on its phone.
- A viewer no longer sees **Add reading**, **Keg or bottle it**, **Archive Batch** and other
  buttons on a batch that only answered that they may not.
- **On a phone** the dashboard no longer grows past the screen with a long batch name, which
  cut off the right half of every card, and the yearly record keeps its litres on the sheet.
  On a tablet, Delete is on the card of an equipment profile, not beside it.
- The readings of a batch are blocks on a phone, with the date, the figures and the buttons in
  view, where the table was twice as wide as the screen (#256).
- **The Brew Schedule** has one menu per task instead of three small buttons side by side, one
  of which deleted the task at once. It asks first now, a delete that was refused no longer
  takes the task off the list, and a new task that could not be saved stays in its box.
- **Resetting a brew-day timer** asks first. The button stood where Start had been, so a double
  tap with wet hands took the start time of the mash or the boil away again.
- The question marks beside the water and equipment figures answer a tap.
- A double tap no longer makes two equipment profiles, shops, references or copies of a recipe,
  nor says that a batch could not change phase after it just did.
- With a keyboard or a screen reader: focus is back on the three dots after a dialog they
  opened, and the boxes of the order, shopping list and batch forms have names. A tap on such a
  name goes to its box.
- **Choosing a style** with the keyboard: Enter on Cancel took the highlighted style, one arrow
  went two styles down. The styles, equipment, products and stock in the windows that let you
  choose, and the phases of a batch, can all be reached with Tab.
- The words on green and orange badges, and the dates on the batch timeline, are readable in the
  light theme.
- **When something fails, HoppyBrew says it in plain words.** It showed "Internal Server Error",
  "HTTP 502: Bad Gateway" or "Failed to fetch". Now it says what happened and what you can do.
  When the connection drops while something is saved, it tells you to look whether it was saved
  before you try again, so a batch is not made twice.
- **What could not be loaded no longer looks empty.** The calendar said "No upcoming events", a
  new product "You need to create a supplier first", the video library that it was not set up,
  and the log that there was none, when the server had only failed to answer. They say so now,
  and most have a **Try again** button.
- **Brew day tells you when it has no mash alarm.** When the mash steps could not be loaded it
  said that no mash profile was selected, and no alarm rang at the end of the mash. Now it says
  why, with **Try again**. Saving your heating times to the equipment no longer replaces what it
  learned from earlier brews when that could not be read first.
- **New Batch says what is missing.** Without a recipe the form was a dead end without a word. A
  recipe with nothing in it became a batch with nothing in it. The form now sends you to the
  recipe first, and says when your stock could not be checked.
- A new recipe that cannot be saved names the boxes to fill in: "Fill in first: Batch Size, Boil
  Time." instead of "Required fields are missing or invalid".
- **BeerXML Import** is in the menu, under **Tools**. The only link to it was on the Getting
  started card, which goes away with your first batch.
- **Slovak and Czech say what the English says** in some seventy more places. The advice for
  swallowed cleaner speaks to you in both; a warning about bottles that can burst says "bottle"
  and not "pack"; specific gravity is no longer called specific weight; sorbate has one name;
  and figures inside texts have a decimal comma.
- The calendar names its days and months in Slovak and Czech.
- Words that stayed English in Slovak and Czech are translated: the stage of a batch on the
  timeline, "today" and "tomorrow" on the dashboard, mash step types, and the kinds of
  products and shopping list lines.
- Deleting an account that still owns something says what it owns in Slovak and Czech, where
  it said "36 recipes and 34 batches" in English.
- Every search finds a name typed without its accents: "zatecky" finds "Žatecký" in the
  recipes, batches, stock, shopping list, shops, profiles and styles, and in the products
  of the shops. Lists by name are in the order of the chosen alphabet.
- **Figures have a decimal comma in Slovak and Czech** on every page: "1,048", "5,2%" and
  "20,0 L" instead of "1.048", "5.2%" and "20.0 L". The boxes take a comma or a point, as
  before.

## [2.17.0] - 2026-12-25

### Added

- **HoppyBrew in Slovak and Czech.** Choose your language in **Settings → Language**.
  The whole app is translated, with the flavour wheel and its cards, and you can
  search the wheel in your language too. Recipes, notes, product names and the notifications on your phone stay in
  the language they were written in. How to help or add a language is in
  [docs/translating.md](docs/translating.md).
- **A yearly record to print.** **Batches → Yearly record** lists what you brewed in a
  year, with the date and the litres of every batch and the total. It uses the litres
  you packaged, else those in the fermenter, else the planned size, which it marks.
  Some countries ask home brewers for such a list; ask your customs office what yours
  has to show.

### Fixed

- **The temperature charts are back on Planning.** The mash and fermentation cards
  showed an empty box where the chart belongs.
- **A new batch takes over the equipment of its recipe**, with its losses and water
  amounts (#127).
- **What you order for a recipe counts as stock for its batch**, also when the shop
  calls it something else: "Pale ale malt 1 kg" for "Pale Malt". Planning kept saying
  it was missing, and brew day did not take it from stock.
- **Make it mine knows caramel malts by their colour**, such as "Caramel 40L" or
  "Caramel malt 100 EBC". It did not find them, or chose a much darker one (#126).
- The time of a hop addition at the start of the boil no longer prints over the
  scale of the boil schedule.
- **The AI chat keeps to your language.** It is now told so right next to your
  question; Mistral had once answered an English question in German.

## [2.16.0] - 2026-12-25

The AI chat can choose the profiles of a batch.

**Database:** a new empty column, `ai_proposals.batch_id`. The upgrade adds it by
itself.

### Added

- **The AI chat can choose the profiles of a batch.** Open the batch and ask for its
  mash, target water or fermentation profile. A card shows which of your profiles it
  suggests and why, and **Apply to this batch** sets them. Nothing changes before
  you press it (#125).

### Fixed

- **Make it mine failed with an error for many recipes**: whenever a yeast without a
  stated attenuation was among the possible replacements, such as for US-05 (#125).

## [2.15.0] - 2026-12-25

Turn a recipe into one you can buy and brew.

**Database:** two new empty columns, `recipes.made_from_recipe_id` and
`scraping_suppliers.delivery`. The upgrade adds them by itself.

### Added

- **Make it mine.** In the menu of a beer recipe: turn it into one you can buy and
  brew. Set your size, and HoppyBrew finds each ingredient in the catalogue of
  your shops or proposes something close. You see how the taste, the figures and
  the price change, compare up to three ways to buy it with delivery, and save it
  as your own recipe, with a link to the original and your shopping list filled
  in. It works without an AI. See
  [docs/make-it-mine.md](docs/make-it-mine.md) (#121).
- **Two beers compared.** The expected flavours of your version next to the
  original: what is gone, weaker, stronger, new and the same. Also in Planning, for
  a batch of a recipe you made this way.
- **Delivery prices of a shop.** Open the shop, press **Edit** and fill in what a
  parcel costs. Austria and Hungary are in the list of countries.
- **The AI chat can convert a recipe** to your size and to what you can buy. It
  hears whether an ingredient is for sale, not where or at what price. A change
  you save as a new recipe now links to the original.

### Changed

- **Ordering in Planning starts from the full amount** the batch needs, whatever
  is in stock. When you have some, **Only what is missing** is one press away.

### Fixed

- A batch of a recipe with only estimated figures, as every recipe written in the
  app has, shows them. Planning showed an OG of 1.064, 6% and an unrounded IBU
  whatever the recipe was, and the ABV on the fermentation chart had no OG to start
  from until one was measured. The dashboard and the brew-day figures compare
  with those estimates too.
- On the dashboard, the FG of a sweetened cider is compared with the plan as it was
  before the sweetener went in.
- The colour of a malt that a shop lists is kept when its catalogue is read.
- **The AI chat's model list** in Settings is a real list: each model once, what we
  recommend first and then the newest, with when it came out. It offered only names
  like the one already in the box, and the same model under many names (#123).
- Settings said that Mistral keeps your data in the EU by default. Mistral does not
  promise where a question sent to its general address is processed, so that is gone.
- Setting up Mistral mentions switching on pay-as-you-go, which it needs besides
  credit.

## [2.14.0] - 2026-12-25

Brewing takes the ingredients out of your stock, and the colours are livelier.
There are no database changes.

### Added

- **Brewing takes the ingredients out of stock.** Until now nothing did, so the
  stock never went down. **Start Brew Day** first shows what comes out of your
  stock: every ingredient ticked, with the full amount and the stock item it is
  taken from. Untick a line to leave it out, or choose **Change** for another
  amount or another stock item. The message afterwards has an **Undo**, and
  nothing is taken twice. If your stock cannot be read, the brew day starts all
  the same and the app tells you (#119).
- **Stock for this batch** in the batch's menu shows what was taken, puts it
  back, and takes the ingredients for a batch that was brewed without it.

### Changed

- **Livelier colours.** The brown and cream of 2.13.0 looked like a screen with a
  night filter on. The dark theme is now a deep blue and the light theme a cool
  light blue, so that gold, copper and hop green stand
  out (#118).
- **Colour in more places.** On the dashboard each phase has the colour of its
  stage, each beer is a glass in its own colour, and temperature has its own
  colour next to gravity. The icons of the menu are coloured too.
- Planning has its own colour, a pale blue, instead of the grey of an archived
  batch.
- Ordering an ingredient from a shop links that product to it for the batch when
  you have none in stock, so the malt is found on brew day under the shop's name.
- The planning page says "Taken" once the batch has taken an ingredient from
  stock.

### Fixed

- **Stock is found by its link before its name.** Malt bought under a shop's name
  counted as missing. The check of a recipe, the planning page and what a brew
  takes now follow the same rule: the product linked to the batch, the stock item
  linked to the recipe, then the exact name.

## [2.13.0] - 2026-12-25

New colours for the app, the website and the recipe site, and Mistral for the AI
chat. There are no database changes.

### Added

- **Mistral for the AI chat**, and it is the one we suggest if you have no
  preference: a European company that keeps your data in the EU by default, with
  one model for the chat and for reading photos. Settings says what to do before
  you make the key: the free plan does not include this, and your data may be
  used to improve their models until you switch that off. The other providers
  work as before.

### Changed

- **New colours: stout and foam.** The dark theme is a warm brown and the light
  theme is cream, with the same care for both. Each stage of a batch, each
  ingredient and each kind of message has one colour that is the same on every
  page, chart and calendar, and they can be told apart if you are colour-blind.
- **Lit by the beer.** A batch fades from the colour of its beer to the colour
  of its stage, and a recipe card glows in the colour of its beer.
- **One beer colour everywhere.** The glass, the style pages, the malt swatches
  and the recipe list used different scales, so the same beer could be lemon on
  one page and gold on another.
- The menu stays dark in the light theme, and "Ready to Drink" in the calendar is
  gold.

### Fixed

- The bar of the installed app was still blue. The bar and the splash screen now
  match the menu (#99).
- The month labels on the Batch Timeline were drawn on top of each other when the
  batches covered more than a year or so (#113).
- An address that does not exist showed a plain white page without the menu. It
  now says so in the app itself, and an error that stops the app has a page of its
  own with a button to reload (#114).

## [2.12.0] - 2026-12-24

Ratings for the shared recipes, a new logo, and a warning for a cider that was
sweetened too early. There are no database changes.

### Added

- **Ratings for shared recipes.** Brewed one? Choose **Rate it** on the recipe,
  or on your copy of it, give it 1 to 5 stars and say how it went. HoppyBrew
  fills in a form on GitHub, which you send under your own name. The list shows
  each recipe's rating and can be sorted by **Best rated**, and a recipe that
  others have brewed no longer says "Not brewed yet". Notes are shown after
  somebody has read them.
- **Trending** in Shared Recipes: the recipes that were rated most in the last
  month first. The choice appears once at least three recipes were rated in the
  last three months (#90).

### Changed

- **A new logo**: a beer mug with a hop cone on it, on dark green, with the
  name in its own lettering. It is on the home-screen icon, in the browser tab,
  in the menu and on the sign-in page. A phone that has HoppyBrew installed may
  take a day or more to change its icon.
- Issues on GitHub are short forms now, instead of long lists of headings
  (#97).

### Fixed

- **A cider sweetened too early is no longer called safe.** Sorbate does not
  stop a yeast that is already working. When the sweetener went in before the
  cider was stabilised, or before the wait was over, the batch and the packaging
  sheet now say so, because bottles could burst (#92).
- Settings tells a brewer or a viewer that an administrator sets up the AI chat.
  Until now the card was simply missing (#91).
- The number tiles above the batch list count the chosen beverage, like the list
  below them (#95).
- The style bars of a recipe were drawn wrong for a style or a recipe outside
  their usual scale. The bar now makes room for them (#96).

## [2.11.0] - 2026-12-23

A Tasting Journal for what you drink elsewhere, with photos and also offline,
and the flavours to expect from your own batches, now and in a few months. It
has three small database migrations (0105 to 0107), which run by themselves at
startup.

### Added

- **Several tastings for a batch**, each with its own date, so you can follow
  how a beer or cider develops. Add, change and delete them on the finished
  batch, and under **Setup** while it conditions. The latest is on top. When
  you pick a flavour you can also say how strong it was: a hint, clear or
  strong. (#83)
- **Expected flavours** for a batch and a recipe: the flavour wheel with the
  flavours the ingredients should give, each a hint, clear or strong, and the
  reason, such as which hop and when it went in. Tap one for its card. After a
  tasting, the same wheel shows what you expected and found, expected and did
  not find, and found without expecting it. It is the new **Flavour** view
  while a batch conditions, and folded on Planning, on a completed batch and on
  a recipe. It knows about 140 hops and the common malts, yeasts, spices, fruit
  and cider ingredients, says which of yours it does not know, and works
  offline and without AI. How it is worked out is in
  [docs/expected-flavours.md](docs/expected-flavours.md). (#82)
- **How the flavours change over time**: a packaged batch has a slider over its
  expected flavours, from the day it was packaged to six months, starting at
  today. The wheel and the list follow it, and it says what has faded, what has
  grown and what may appear, such as wet cardboard, each with a short reason. It
  also says when a beer of this kind is at its best. It counts with the storage
  temperature, kegs or bottles, the hops and the strength, and says which
  temperature it assumed when it does not know it. Your tastings are dots on the
  slider: each one is compared with what was expected on its own day, and next to
  how strong a flavour should be is how strong you said it was. (#84)
- **Tasting Journal** in the Library menu, for the beers and ciders you try
  somewhere else. Take a photo of the bottle, the label or the tap list, and
  add a name, a comment, a rating, flavours and if you would drink it again,
  now or later. It works without a connection: everything waits on the phone
  and uploads when there is one again. Drinks are grouped by trip, each trip has
  a short summary, and you can download it all as a zip. Only you can see your
  journal, and the place where a photo was taken never leaves your phone. Open
  HoppyBrew once with a connection before a trip. Limits and details are in
  [docs/tasting-journal.md](docs/tasting-journal.md). (#85)
- **The AI can read the photos in your Tasting Journal**, when the AI chat is set
  up. It suggests the name, brewery, style, ABV, IBU and hops that are printed on
  a label, next to what you wrote, and you choose what to take. From a tap list
  you tick the drinks you had. After a trip it can read all drinks without a name
  in one go. It says who receives the photo and asks before the first one; each
  photo counts as one question of the daily limit. It needs a model that can
  read pictures. (#86)
- The AI chat can look in your own Tasting Journal, and a trip has a button that
  asks it for a recipe like the drinks you liked. (#86)

### Changed

- On a connection that does not answer, a page opens after four seconds instead
  of staying blank. (#85)
- Deleting an account also deletes its Tasting Journal. (#85)
- The tasting a batch already had is now the first one in its list. Its date
  was never stored, so it says "Date unknown" until you fill it in. (#83)
- The AI chat is told all dated tastings of a batch, up to the latest eight,
  instead of only one. (#83)
- Updated dependencies: SQLAlchemy 2.1, uvicorn 0.58, psycopg 3.3.10,
  python-multipart 0.0.37, pydantic-settings 2.16, pydantic-extra-types 2.11,
  VueUse 15, the icon set and Playwright.
- Expected flavours: an ingredient saved in the wrong list, such as lactose
  among the hops, is now recognised, and so is "coffe" for coffee. (#84)

## [2.10.0] - 2026-12-22

An optional AI chat, a Flavour Wheel for learning to name what you taste, and
two new ways to look through the styles. This release has two small database
migrations (0103 and 0104), which run by themselves at startup: pull the new
image and restart.

### Added

- **AI chat**, optional and off until an administrator connects a provider in
  Settings: Anthropic, OpenAI, or an OpenAI-compatible server such as Ollama on
  your own computer. Ask about your recipes, batches and stock in a panel beside
  the page. It can suggest a beer or cider recipe, or a change to one, with the
  figures worked out by HoppyBrew. Nothing is saved until you accept it. The
  provider bills the owner of the key. What is sent, the costs and the limits
  are in [docs/ai-chat.md](docs/ai-chat.md). (#71)
- **Flavour Wheel** in the Library menu, for learning to name what you taste
  in beer and cider. 86 flavours in everyday words, from fresh bread to soap
  and wet cardboard, as a wheel to zoom into, as a list, through a search that
  knows words like "butter" or "nail polish", or through a few questions when
  you cannot name it. Each flavour says where it comes from and where it
  belongs. For one that should not be there, it says why it happens, whether
  it is safe, whether it goes away, and what to do now and next time. (#73)
- **Pick flavours** for a batch, next to the tasting notes and the rating.
  They show on the batch, and tapping one opens its card. (#73)
- A tasting can be written while the beer is still conditioning, from
  **Setup** on the conditioning page. (#73)
- **Chart view on the Styles page**: every style as a row, grouped by family,
  with the guideline's alcohol and bitterness ranges as bars in the beer's own
  colour. Your recipes and the shared recipes are marked on the bars. It shows
  one guideline at a time; pick another under Source. (#70)
- **Find by taste** on the Styles page: choose a taste (hoppy, roasty, tart,
  apple and pear, ...), then a finer one, and see which styles have it and
  which of your own and the shared recipes are in that style. (#70)
- Shared Recipes can be opened on one style with `?style=` in the address.
  (#70)
- A message when a new version of HoppyBrew is ready, with a Reload button. An
  open or installed app used to stay on the old version, without a word, until
  every HoppyBrew window was closed. (#58)

### Changed

- An open connection can no longer hold up a restart: the container stops
  within a few seconds. (#71)
- **Edit tasting** is no longer shown to viewers, who could not save it.
  (#73)
- Your server now also asks for the list of shared recipes when somebody opens
  the chart or Find by taste, not only on the Shared Recipes page. It still
  sends nothing about your install, and an empty
  `HOPPYBREW_SHARED_RECIPES_URL` still switches it off. (#70)
- Updated dependencies: starlette 1.11, pydantic 2.14, httpx 0.29, redis client
  8, passlib 1.9 (existing passwords keep working), Vue 3.5.48, vue-router 5.7,
  the PWA module 2, jsdom 31 and the Node base image. Removed two frontend
  packages that nothing used (`uuid`, `@tanstack/vue-table`) and turned off a
  developer-only Tailwind viewer that relied on a package with an open
  advisory. (#57, #72)

## [2.9.1] - 2026-12-22

A fix for the dashboard's warnings. No database migration: pull the new image
and restart.

### Fixed

- The dashboard no longer calls a task overdue while it is still running (a
  14-day Conditioning was "overdue" on its second day), nor one the batch has
  moved past, such as Cold Crash and Kegging Day once the beer is in kegs. (#55)

## [2.9.0] - 2026-12-22

Shared Recipes: a public collection of beer and cider recipes, inside the app.
This release has a small database migration (0102), which runs by itself at
startup: pull the new image and restart.

The collection is at <https://hoppybrew.github.io/recipes/>. It starts with 25
beers and 4 ciders written for it; nobody has brewed them yet, and they say
so.

### Added

- **Shared Recipes** in the Library menu: search the collection, filter it by
  beer or cider and by style, and copy a recipe to your own recipes. The copy
  keeps its author, its licence (CC BY 4.0) and a link to the original. (#52)
- **Share** on a recipe of your own: see exactly what will be public, then
  submit it through a form on GitHub. Notes are left out unless you tick them,
  and prices, suppliers, stock and batches are never included. A person reads
  every recipe before it is added. (#52)
- Setting `HOPPYBREW_SHARED_RECIPES_URL`: where the shared recipes come from.
  Leave it empty to switch them off. Your server contacts the address only
  when somebody opens the page, and sends nothing about your install. (#52)

## [2.8.0] - 2026-12-22

Cider styles: a cider recipe can now be compared with 16 cider and perry
styles on OG, FG and ABV. There is no database migration: pull the new image
and restart, then press **Refresh** once on the Styles page to load them.

### Added

- The 16 cider and perry styles of the BJCP 2025 cider guidelines, as OG, FG
  and ABV ranges with a link to each style's description on bjcp.org. They
  come with Load styles or Refresh on the Styles page and need no internet
  access. (#51)
- An All / Beer / Cider filter on the Styles page, shown once the list holds
  both. (#51)
- The styles CSV export has Category, Beverage and Source URL columns, and the
  import reads them. (#51)
- "Try again" on a style refresh that failed. (#51)

### Changed

- "Beer Styles" is now "Styles" in the sidebar and on the page. (#51)
- Cider styles show no IBU or colour. When sorting by a figure, styles without
  it come last. (#51)
- Style gravities are written with three decimals: 1.050-1.060, not 1.05-1.06.
  (#51)
- A style refresh no longer fails as a whole when one guideline site cannot be
  reached. (#51)

### Fixed

- One shopping-list row with an unknown priority, category or status, or with
  no priority, made the shopping list and the Orders page show "Internal
  server error". Such a row now reads as the default. (#50)
- A list's view or type filter was not remembered when it was changed on a
  second visit to the page. (#51)
- A cider style exported to CSV and imported elsewhere became a beer style
  without its category. (#51)

## [2.7.0] - 2026-12-22

Cider is now complete from juice to glass: stabilise it, back-sweeten it, and
see the ABV that is left. There is no database migration: pull the new image
and restart.

An existing install does not get the cider starter ingredients by itself. Add
them with `python -m seeds starter_library`; it only adds names you do not
have.

### Added

- **Stabilise** a cider after fermentation: sorbate and Campden with their
  doses, a 24 hour wait with a countdown, and a task on the Brew Schedule.
  (#46)
- **Back-sweeten** a cider: record what went in, with the gravity before and
  after. A helper works out how much juice reaches the sweetness you want.
  (#46)
- **Fermented and final ABV**: the final figure allows for the litres that
  back-sweetening added, and is stored when you package. (#46)
- **Re-fermentation warning** when a fermentable sweetener goes into a cider
  that was not stabilised, or was stabilised with Campden but no sorbate:
  bottles can burst. It shows on the Back-sweeten card, the packaging sheet
  and the Conditioning page. (#46, #47)
- **Priming notes** on the packaging sheet: priming sugar will not carbonate a
  cider stabilised with sorbate, and over-carbonates one that can ferment
  again. (#47)
- The fermentation trend marks the back-sweetening. The gravity rise it causes
  no longer lowers the ABV on the chart or sets off the gravity-jump alert.
  (#46)
- Dashboard: key figures are split by type, and the "In progress" board marks
  each batch, once you have both beer and cider. (#46, #47)
- Demo data has a cider recipe and a cider batch. (#47)
- README has a Cider section, and `docs/beverage-types.md` describes how it
  works. (#47)
- API: `POST /calculators/back-sweeten`; batches return `finishing`; the
  dashboard summary's batches and the Home Assistant data carry
  `beverage_type`. (#46, #47)

### Changed

- A cider's planning page shows a yeast line in place of the beer pitch-rate
  calculator. (#46)
- The recipe list's average ABV follows the type filter. (#46)

### Known limitations

- The app does not compare when a cider was sweetened with when it was
  stabilised. Stabilise first and wait the 24 hours: sorbate does not stop
  yeast that is already working.

## [2.6.0] - 2026-12-22

A batch in several kegs can now say so, and each keg gets its own carbonation
estimate. This release has a small database migration (0101), which runs by
itself at startup: pull the new image and restart.

### Added

- **Kegs on the packaging record**: list the kegs one by one, each with its
  size and how much went in (typed, or full, three quarters or half), and a
  name if you like. The packaged volume is their sum. Listing kegs is
  optional; without them a single volume works as before. (#44)
- **One estimate per keg on the Conditioning page**: the header draws one keg
  per keg, and the trend one carbonation curve per fill level. A keg with less
  in it carbonates sooner and gets its own ready date. It is still an
  estimate, worked out from the depth of the beer. (#44)
- API: `POST /batches/{id}/package` accepts `kegs`, and batches return them;
  `GET /batches/{id}/conditioning/carbonation` adds `kegs` and `curves`, with
  the existing fields describing the slowest keg. (#44)

## [2.5.0] - 2026-12-22

HoppyBrew can now make cider. A recipe and a batch each say what they make;
everything for beer works as before. This release has two small database
migrations (0099 and 0100), which run by themselves at startup: pull the new
image and restart.

Still to come for cider: stabilising and back-sweetening after fermentation,
with the final ABV that follows from them.

### Added

- **Cider recipes**: the new-recipe form asks what you are making. A cider has
  juice in litres with its gravity (SG or Brix), sugars and sweeteners by
  weight, and additives (nutrient, enzyme, stabiliser, acid, tannin) instead
  of hops and miscs. It has no mash, boil, hops, water, IBU or colour. (#40)
- **Estimated OG, FG and ABV for a cider** from the juice blend and the added
  sugars. The FG assumes the must ferments dry, and a sweetener marked "yeast
  does not ferment it" stays in; a typed target FG takes precedence. (#40)
- **Preservative warning** when a juice is marked as containing preservatives
  (sorbate or benzoate): fermentation may not start. (#40)
- **Cider styles** are tagged as such, and the style picker and style matching
  only offer styles of the recipe's type. (#40)
- **Cider batches**: start a batch from a cider recipe and follow it to the
  keg or bottle. Planning shows juice and sugars, additives, yeast and the
  fermentation profile. (#42)
- **A "Must" phase** in place of the brew day for a cider: prepare the must
  (measured volume and OG), treat it with Campden or pectic enzyme (optional,
  with a 24 hour wait shown as a countdown and as a task on the Brew Schedule
  and calendar), pitch the yeast, clean up. Pitching while the wait is still
  running gives a warning. (#42)
- **Fermentation, packaging and conditioning** work for a cider with cider
  figures, and the batch header shows the type. The new-batch form can narrow
  the recipes by type. (#42)
- **Starter library entries** for juices, apple juice concentrate, honey,
  sweeteners that do not ferment, and the cider additives (Campden, potassium
  sorbate, pectic enzyme, yeast nutrient, acid blend, tannin). New installs
  get them at first start. On an existing install, add them with
  `docker compose exec app python -m seeds starter_library`; it only adds what
  is missing. (#40)
- API: `GET/POST/DELETE /batches/{id}/steps` for recorded process steps;
  `amount_is_weight`, `pasteurised` and `has_preservatives` on recipe
  fermentables; `beverage_type` on styles, with a `beverage_type` filter on
  the style list, suggest and match endpoints. (#40, #42)

### Changed

- BeerXML export is for beer only: exporting a cider recipe answers 409, and
  the bulk export leaves ciders out. (#40)

### Fixed

- The style picker on the new-recipe form and on the recipe page offered only
  the first 100 styles. It now offers all of them. (#41)
- The stock check on the new-batch form no longer lists juice, which is not
  kept in stock, as missing. (#42)

## [2.4.0] - 2026-12-21

The Conditioning page is rebuilt to work like the Fermentation page, and it
now estimates how carbonated the beer is. This release has two small database
migrations (0097 and 0098), which run by themselves at startup: pull the new
image and restart.

### Changed

- **Conditioning page**: one compact header with a view switch (**Trend**,
  **Readings**, **Notes**, **Setup**) replaces the stacked cards; the chosen
  view is remembered per batch. A line under the header shows the target
  temperature and regulator pressure and the latest reading. (#38)
- **The conditioning trend starts at packaging** and shows only what was
  measured there: manual temperature and pressure readings, target lines and
  notes. Device readings, gravity and attenuation no longer appear on this
  page; they stay on the Fermentation page. (#38)
- **Setup** gathers the packaging record, the regulator pressure guide, the
  dates, the notes and the bottle priming record in one place. (#38)
- **Adding a reading while conditioning** asks for temperature and pressure
  first, with gravity and pH tucked away. (#38)

### Added

- **Carbonation estimate** for kegs and bottles: a keg or bottle in the header
  fills as the beer carbonates, with the estimated CO2 volumes against the
  target and an estimated ready date, and the trend draws the estimated curve
  (solid up to now, dashed ahead). It is an estimate, not a measurement, and
  is labelled as one. Setup lets you enter the CO2 already in the beer at
  packaging, for example after spunding. (#38)
- **Beverage type** on recipes and batches, as groundwork for cider. Every
  existing recipe and batch is a beer and nothing changes for beer; cider
  cannot be created in the app yet. The type badge and filter on the recipe
  and batch lists appear only once a list holds more than one type. The design
  is in `docs/beverage-types.md`. (#37)
- API: `GET /batches/{id}/conditioning/carbonation`; `source` and `since`
  filters on `GET /batches/{id}/fermentation/readings`; `packaged_co2_volumes`
  on batches; `beverage_type` on recipes and batches, with a `beverage_type`
  filter on both lists. (#37, #38)

## [2.3.0] - 2026-12-21

Kegging or bottling is now the step from Fermentation into Conditioning: the
beer conditions and carbonates in the keg or the bottle. This release has a
small database migration (0096), which runs by itself at startup: pull the new
image and restart.

### Changed

- **Batch phases** are now Planning, Brewing, Fermentation, Conditioning and
  Complete. **Keg or bottle it** on the Fermentation page records the
  packaging and moves the batch into Conditioning; the separate Packaging page
  is gone. Batches still in the old packaging status are moved to conditioning
  by the migration. (#35)
- **The Conditioning page follows the packaging**: a summary with **Finish**,
  then the carbonation guide for kegs or a bottle-conditioning card for
  bottles (priming record, 18-22 °C for about 2-3 weeks, a test date), then
  the trend. The cold crash and dry hop card and the planned packaging row
  are removed; both steps already show on the Fermentation page from the
  fermentation plan. (#35)
- **One keg temperature**: the conditioning temperature is the keg
  temperature the carbonation guide works from. (#35)
- API: `POST /batches/{id}/package` moves a fermenting batch into conditioning
  and only records on a batch already conditioning; nothing moves into the
  `packaging` status any more, and a complete batch goes back to conditioning.
  Brewfather imports map "packaging" to conditioning. (#35)

### Added

- **How did you package it? Kegs / Bottles**: a batch that was moved to
  Conditioning without a packaging record can record it there, without
  changing its status. (#35)

### Fixed

- Conditioning starts on the packaging date unless you typed a date yourself,
  and packaging writes its status note on the batch timeline. (#35)

### Maintenance

- Dependency updates: beautifulsoup4 4.15.0, eslint-config-prettier 10.2.0 and
  five GitHub Actions. (#2, #4, #5, #6, #9, #11, #15)
- A made-up YouTube key in the tests no longer looks like a Google API key.
  (#34)

## [2.2.1] - 2026-12-21

No database migration: pull the new image and restart.

### Fixed

- **Seed Defaults** on the Brew Schedule card no longer adds a Dry Hop day to
  every batch: it is added only when the batch has a dry-hop addition, and
  dated so the hops come out at the default cold crash. Existing tasks are not
  changed. (#32)

## [2.2.0] - 2026-12-21

Keg conditioning: the Conditioning page now says what temperature and
regulator pressure to use, shows the batch's trend, and takes readings by
hand. No database migration: pull the new image and restart.

### Added

- **Carbonation guide** on the Conditioning page (and the Packaged page while
  it carbonates): the regulator pressure, in psi and bar, and the keg
  temperature for your target CO2 volumes. The target defaults from the batch,
  else from the recipe's style family, and can be saved onto the batch. (#30)
- **Trend on the Conditioning and Packaged pages**: the whole batch's chart,
  with the conditioning part shaded and the packaging date marked. **Add
  reading** takes keg readings by hand (temperature from your controller,
  pressure from the regulator; gravity is optional), listed under the chart.
  (#30)
- **Suggested keg pressure** in the packaging sheet's forced carbonation, with
  a **Use** button that never overwrites what you typed. (#30)

### Changed

- **Packaging a batch unassigns its hydrometers** (e.g. an iSpindel) and
  closes their assignment history, so they stop adding readings to a batch
  that has left the fermenter. The Conditioning page notes when one is still
  assigned. (#30)
- API: `PUT /batches/{id}` accepts `target_co2_volumes` and `carb_temp_c`;
  `POST /batches/{id}/package` returns `unassigned_devices`. (#30)

## [2.1.1] - 2026-12-15

Polish from the first fresh-install tests: clearer recipe pages, a VAT rate
you choose yourself, more currencies, one date format, and documentation that
matches the app. No database migration: pull the new image and restart.

### Added

- **VAT rate setting** under Settings > User Preferences, blank by default.
  The shopping list no longer assumes a fixed 20 %. Each order keeps the rate
  it was placed at, and an install with older orders keeps its numbers: it
  reads as 20 % until you change it. (#27)
- **USD and CHF** as currencies. (#27)

### Changed

- **Recipe pages**: a visible Edit button; the create form asks for the recipe
  type and a target OG and FG, shows units, and no longer asks for ABV, IBU and
  colour (they are worked out from the ingredients); the "Unlinked" badge only
  appears once you have stock items; an empty recipe shows a neutral glass and
  "--" instead of zeros. (#25)
- **Dates and times** use one format everywhere, in your browser's locale, with
  the month written as a word. (#27)
- **Beer Styles**: missing ABV, IBU and colour values are hidden, long names
  wrap, and the refresh status is a plain sentence. (#27)
- Opening `/docs` or `/redoc` in a browser while signed out shows a "Sign in to
  HoppyBrew first" page instead of raw JSON. (#27)
- **Quieter logs**: database migration steps are only listed with
  `LOG_LEVEL=DEBUG`; warnings and errors still show. (#26)

### Fixed

- Dashboard batch tiles no longer repeat the batch number ("#1 #1"). (#27)
- Viewers no longer get a 403 in the browser console on the Beer Styles page.
  (#27)
- The server's fallback exchange rates (used when the ECB cannot be reached)
  now include CHF, DKK, SEK and NOK instead of converting them 1:1. (#27)

### Removed

- The `/debug-api` page, which was a 404 in every release build. (#26)

### Documentation

- The API docs, authentication guide and wiki describe sign-in as it works:
  every API route except sign-in, sign-out, the health checks and device
  ingest needs a token; the roles are viewer, brewer and admin; `/docs` needs
  a sign-in unless `API_DOCS=public`. The Home Assistant guide explains how to
  turn its endpoints on and send a token. (#28)
- The wiki's install, operations, troubleshooting and onboarding pages follow
  the README quick start. (#28)
- ROADMAP.md is now a short public roadmap; ideas are welcome in GitHub
  Discussions. (#28)
- Examples throughout use generic shop names and addresses. (#26)

## [2.1.0] - 2026-12-15

Makes a brand-new install usable on its own: you can now build a recipe from
scratch in the app, and a new database starts with an ingredient library.
Upgrading from 2.0.0 is in place: pull the new image and restart.

### Added

- **Recipe ingredients in the app**: on a recipe's page, brewers choose Edit to
  add, change and remove fermentables, hops, yeasts and other ingredients, with
  suggestions from the ingredient library. IBU and colour update as hops and
  malts change. (#20)
- **Estimated OG, FG and ABV**: worked out from the malts (at the recipe's or
  the equipment's brewhouse efficiency, with the same maths as brew-day
  planning) and the yeast's attenuation, so a recipe built in the app has an
  IBU as soon as it has malts. Estimates are marked "(est.)"; figures you type
  or import are never overwritten. The recipe edit form now takes an OG and
  FG. (#22)
- **Starter ingredient library** on a brand-new database: 24 fermentables,
  20 classic hop varieties, 10 generic yeast types and 6 common additions, all
  with generic names and free to reuse. Existing installs can add it with
  `python -m seeds starter_library`. (#21)
- **Getting started** card on the dashboard of a new install, for brewers and
  admins: change the password, add equipment, create or import a recipe, start
  a batch, plus links to the beer styles and the demo data. (#18)
- The empty **Beer Styles** page explains where styles come from and has a
  **Load styles** button (it downloads the current list and needs internet
  access). (#21)

### Changed

- **The interactive API docs** (`/docs`, `/redoc`, `/openapi.json`) now need a
  sign-in. The new `API_DOCS` setting makes them `public` again or turns them
  `off`; `PRODUCTION=true` still turns them off. (#18)
- The app image is published as `ghcr.io/hoppybrew/hoppybrew`, and
  `docker-compose.example.yml` and the guides now name it.
- Saving a new recipe opens the recipe instead of the dashboard. (#20)
- Colour on the recipe page and in the recipe list follows the EBC/SRM
  setting. (#22)
- Quick start: the download commands use `curl -fsSL`, so a failed download
  stops with an error instead of saving an error page as a file. Step 5 says
  where `http://localhost:3010/` works and how to reach HoppyBrew from other
  devices. SUPPORT.md says how often issues are looked at. (#18)

### Fixed

- Demo data (`HOPPYBREW_DEMO_DATA=true`) is seeded at most once per database:
  after `python -m seeds demo --remove`, a restart no longer brings it back or
  re-creates the demo accounts. (#18)
- Yeast amounts that aren't weights show as packs ("1 pkg") instead of "1.00 g",
  hops and other ingredients without a time no longer show "null min", and the
  stock-link button is visible on touch screens. (#20)

### Removed

- The unused per-service Dockerfiles; the app ships as one image built from
  the root `Dockerfile`. (#19)

## [2.0.0] - 2026-12-14

The first public release of HoppyBrew, and the first release since 1.1.1. It
covers a year of work. Read **Upgrading from 1.1.x** before you move an
existing install: a 1.1.x database is not upgraded in place, which is why
this is a new major version.

**Licence:** HoppyBrew is now licensed under the **GNU AGPL-3.0-or-later**
(it was MIT). You can still run, change and share it freely. If you run a
changed copy as a service for other people, you must offer them your source.
You can support the project on Liberapay (link in the README and under
Settings → About). (#771)

### Added

- **Guided brew day**: phases from setup through mashing, boil and chilling,
  a live session timer, mash and boil graphs with timers, ramp-to-boil,
  a whirlpool/hop-stand step, a sparge-water heating alarm, and a heat profile
  of your kettle that it learns from earlier brews (#66, #192, #196, #199,
  #201, #204, #205, #206, #207, #213, #465)
- **Volumes and efficiency**: record the volume at each brew-day step, see
  where the wort went, plan water from the losses your brews actually had, and
  get a measured brewhouse efficiency with the OG it predicts in planning
  (#495, #506, #525, #534, #543)
- Brew day: spills, liquid left in the kettle, pre-boil gravity and OG, and
  the time of each reading, broken down part by part, with a button to copy
  measured figures into the equipment profile (#728)
- **Water chemistry**: ion radar chart with style-based target ranges, a
  default RO source water on first run, and a mash pH you can predict, measure
  and correct, taking the grist into account (#37, #135, #145, #203, #493)
- **The whole batch lifecycle**: conditioning, a packaging sheet for bottles
  and kegs (priming sugar, CO₂), complete and archive, plus "Back to
  conditioning" from packaging. The calendar uses the real dates (#404, #406,
  #408, #410, #666)
- **Hydrometers**: iSpindel readings are received over your LAN with a token
  per device, calibrated in HoppyBrew from the tilt angle, and can be passed
  on to Brewfather (#394, #395, #466, #469, #470)
- **Fermentation page**: one chart with a colour per fermenter, plan vs
  actual, timeline notes, a readings table, points you can hide, zoom and pan
  that work on a phone, attenuation per fermenter and per batch, and a wort
  card with as-brewed ABV, IBU and colour (#467, #471, #473, #476, #477, #501,
  #513, #703)
- **Dashboard** as a brewery control room: what needs attention, live
  vessels with sparklines, what's next, and colour-coded stat cards (#130,
  #472, #474, #496)
- Optional **push notifications** through your own ntfy server (or ntfy.sh),
  set per user: mash done, heat sparge water, boil additions, boil done,
  hydrometer gone quiet (#468)
- **Several users**: an admin Users page, admin / brewer / viewer roles, and
  recipes, batches and profiles that belong to someone. Existing rows can be
  handed to a user in one step. Settings are stored per user on the server
  (#65, #437, #445, #569, #677)
- Recipes: scale to another batch size, clone, status filters. Batch planning:
  add misc ingredients from the library, correct a batch already in progress,
  and "Start Brew Day". Batch cards show the recipe, style and beer colour
  (#66, #98, #208, #210, #350, #424, #455, #778)
- **Orders and spending**: record past orders from invoices with VAT and
  currency per line, a Spending page, order pages, and a page per supplier
  with its orders and what you spent there (#700, #713, #765, #769, #783)
- **Inventory and shopping**: count the whole stock on a phone and save it in
  one go, jump from a stock item to its batches and orders, table or card
  view on the shopping and supplier lists, and order suggestions in the
  supplier's real pack sizes, with recipe ingredients matched to shop products
  (#128, #342, #343, #490, #526, #533)
- **Product catalogue**: products matched across suppliers, size variants,
  server-side paging, filters and sort, and pictures stored locally (#36, #48,
  #123, #134, #141, #176, #721)
- Products: a category tree, tag filters (fittings, keg systems and so on),
  a grouped view, "goes with" suggestions and the same product at other shops
  (#729, #730, #788)
- **Beer styles**: where each guideline came from, fact-check status, refresh
  from the app, a confidence rating for style matches, and a link to the
  source guideline (#45, #46, #47, #352, #361, #442, #508)
- **Video library**: brewing videos from YouTube with sections, search and
  watch tracking. An admin adds a YouTube Data API key in the app (#571)
- **Brewfather import**: recipes and batches, including packaging, notes and
  tasting, reusing profiles you already have. Also orders, a calendar, batch
  schedule, Gantt timeline and a task list per batch (#38, #50, #137, #151,
  #597, #601, #678)
- Calculators: hop alpha-acid decay, corrected carbonation and priming, yeast
  starter size. The Tools page works in litres, °C, psi and bar (#42, #402,
  #432, #546, #556, #648)
- **Installable app (PWA)** with a sidebar that folds to icons, toast
  messages when something fails, and dark mode throughout (#292, #329, #502,
  #693, #707, #714, #755)
- **Demo data**: `python -m seeds demo` (or `HOPPYBREW_DEMO_DATA=true` on an
  empty database) adds made-up recipes, a batch in each phase and a simulated
  hydrometer. `--remove` takes it all out again (#764)
- **Add-ons**: a plugin folder (`HOPPYBREW_PLUGINS_DIR`) where add-ons can add
  supplier importers, seed data, API routes and background jobs. A broken
  add-on is skipped and never stops the app. Price import for particular shops
  is no longer built in: the app keeps a generic importer for any shop whose
  sitemap lists its product pages, and `examples/plugins` shows how to write
  an add-on for a shop (#753, #780)
- The running version and build are shown in the app and on `/health`
  (`version`, `revision`) (#131, #148, #165, #475)

### Changed

- **One container instead of two**: the app image now serves both the web
  app and the API on one port, next to Postgres. A reverse proxy needs no
  separate `/api` rule (#379)
- **Database migrations** were rebuilt on a fresh baseline and run by
  themselves at startup. A migration that fails now stops the app, with the
  reason in the log. The old automatic schema patching at startup is gone
  (#115, #387, #388, #390, #392)
- The API is served under `/api` only. Request bodies with unknown fields
  are refused, creates answer 201, deletes answer 204, some paths are now
  kebab-case, and lists take `skip`/`limit` (#10, #488, #517, #532, #544,
  #631, #691, #717)
- A sign-in lasts 7 days instead of 30 minutes, and the browser keeps it in
  an HttpOnly cookie instead of local storage (#485, #671)
- On first start with no users, an admin is created with a random password
  that is printed once in the container log. No example password works any
  more (#763)
- Home Assistant endpoints are off unless you set
  `HOPPYBREW_HOME_ASSISTANT=true`. Sign-in and device messages no longer
  assume one particular setup (#754)
- Charts use Apache ECharts and show times in your browser's time zone (they
  showed UTC before) (#773)
- New logo and app icon (#757)
- Colour is stored on one scale and shown in EBC or SRM as you choose, money
  is stored as exact decimals, and every timestamp is time-zone aware (#348,
  #487, #512, #557, #621, #658, #720)
- An equipment profile now describes the kettle, not the batch, and can have
  a picture (#43, #456)
- Phone and tablet pass over every page: nothing scrolls sideways, larger tap
  targets, dialogs that fit in landscape, readable contrast, simpler
  navigation (#122, #328, #338, #340, #353, #529, #633, #641, #674, #696,
  #718, #765, #782)
- Product pages refresh politely (they obey the shop's robots.txt and crawl
  delay), and a shop that is down is reported as unavailable instead of
  failed (#726)
- A new README for people running HoppyBrew at home: screenshots, quick
  start, configuration and upgrading (#775)
- Release images are tagged per version and per commit (`sha-…`), built on
  Debian 13, and ship with an SBOM (#475, #725, #761)

### Fixed

- Deleting a recipe no longer deletes the brew history of its batches.
  Deleting a batch no longer fails on tasks, schedules or yeast harvests.
  Running the seed script no longer wipes a database that has data (#278,
  #332, #334, #500)
- Nothing you type is silently dropped, and bad input gets a clear message
  instead of an error page (#369, #415, #418, #551)
- Recipe pages no longer show values that aren't true, and the New Recipe
  form saves again (#420, #507)
- Hop amounts in grams instead of a ~1000× value, BeerXML units normalised,
  and IBU actually computed, per hop use the way Brewfather does it (#113,
  #116, #121, #160, #570)
- Stock: Record Purchase and Record Usage work again, brewing writes the
  stock ledger, and line costs follow pack sizes (#330, #539, #575, #584,
  #594, #599, #606, #612, #623, #679)
- Planning: saving the batch name no longer moves the brew date a day
  earlier, and malt and hop amounts save (#484, #627)
- The calendar no longer locks up the server, and big lists load faster
  (#337, #339, #347)
- Behind Cloudflare Access: an expired sign-in says so and offers a way back
  in, and phones no longer land on a 404 after signing in (#435, #481, #494)
- Attachments upload to a fresh Docker volume (they failed with a server
  error) (#761)
- A viewer can read the suppliers, so products no longer show their shop as
  "Unknown", and the Products page no longer offers a viewer buttons that
  change something (#781, #789)
- Many smaller fixes across recipes, batches, products, inventory, shopping
  list, suppliers, water, logging and settings (#44, #85, #88, #120, #154, #190,
  #191, #209, #373, #376, #480, #482, #483, #489, #530, #540, #549, #564,
  #565, #572, #573, #578, #588, #592, #603, #605, #617, #651, #652, #655,
  #683, #686, #687, #779)

### Security

- Sign-in is required by default, sign-in and the API are rate-limited, and a
  lost admin password can be reset with `HOPPYBREW_ADMIN_RESET` (#9, #90,
  #102, #106)
- Every endpoint checks the user's role: viewers can only read, and a
  brewer can no longer make itself admin (#282, #437)
- The app refuses to start with the built-in or an example `SECRET_KEY` or
  `DATABASE_PASSWORD`, or an example or too-short `HOPPYBREW_ADMIN_PASSWORD`
  (#257, #759)
- The database is no longer published on your network, and the app port
  listens on 127.0.0.1 by default (#257, #725)
- Cross-site scripting fixed in the Activity Log viewer, only `http(s)`
  addresses become links, and SVG attachments are blocked (#263, #331, #760)
- Supplier URL fetches can't reach your internal network, including through
  DNS rebinding (#268, #553)
- Error responses no longer leak internal details; uploads and request
  bodies have size limits (#275, #335, #531, #576, #583)
- Security headers, a report-only Content Security Policy, and sign-in
  brute-force protection that only trusts proxy headers from
  `TRUSTED_PROXIES` (#582)
- Dependencies updated (Nuxt 4 among them), and CI checks dependencies,
  secrets and licences on every change (#503, #504, #515, #520, #524)
- New guide for running behind a reverse proxy with HTTPS (Caddy, nginx),
  and a current SECURITY.md (#762, #774)

### Removed

- The separate backend and frontend images, and the LibreTranslate container
  from the compose file (translation still works with your own server via
  `LIBRETRANSLATE_URL`) (#379, #475)
- Highcharts (#773)
- The placeholder Library recipe and article pages; `/library` opens Videos
  (#754)
- Settings nothing used: `API_HOST`, `API_PORT`, `API_RELOAD`,
  `HOMEBREWING_API_KEY`, `WEATHER_API_KEY`, `SSL_REDIRECT`, `SMTP_*`,
  `BACKUP_*`, `ALEMBIC_DATABASE_URL`, `SQLALCHEMY_DATABASE_URL` (#763)
- The built-in price importers for particular shops, the four old page
  scrapers and the supplier seed that set them up (#780)
- Old scripts, sample data and documents that no longer applied (#725, #758)

### Upgrading from 1.1.x

- **Back up first**: dump the database and copy your uploads folder.
  `documents/guides/UPGRADE_AND_ROLLBACK.md` has the commands
- **A 1.1.x database is not upgraded in place.** The migration history was
  rebuilt (#387, #388), and 2.0.0 stops at startup on a database it can't
  place. It does not change that database. To bring your recipes over, export
  them as BeerXML from 1.1.x (or use a Brewfather "Export all" file), start
  2.0.0 on a new, empty database, and import them
- **Docker**: run the single app image with Postgres 16, using
  `docker-compose.example.yml` and a copy of `.env.example`. `HOPPYBREW_TAG`
  picks the release and `HOPPYBREW_PORT` the host port (default 3010, on
  127.0.0.1). Uploads live in a volume at `/home/app/uploads`. The app runs
  as uid/gid 1000, so a host folder must be `chown 1000:1000`. `API_URL`,
  `FRONTEND_PUBLIC_API_URL` and `BACKEND_INTERNAL_URL` are no longer needed:
  the browser calls `/api` on the app's own address
- **Required settings**: `SECRET_KEY` (at least 32 characters, e.g.
  `openssl rand -hex 32`) and `DATABASE_PASSWORD`. Without them, or with an
  example value, compose or the app refuses to start
- **First admin**: leave `HOPPYBREW_ADMIN_PASSWORD` blank and read the
  generated password once with `docker compose logs app`, or set your own of
  at least 8 characters
- **New optional settings**: `AUTH_COOKIE_SECURE` (auto/true/false),
  `ACCESS_TOKEN_EXPIRE_MINUTES` (default now 7 days), `PRODUCTION=true` to
  hide the API docs, `LOG_LEVEL`, the `MAX_*` upload limits,
  `REDIS_ENABLED` / `REDIS_URL` for an optional shared cache (#140),
  `HOPPYBREW_HOME_ASSISTANT`, `DEVICE_INGEST_BASE_URL` (the address
  hydrometers should post to), `HOPPYBREW_DEMO_DATA`, `HOPPYBREW_PLUGINS_DIR`,
  and `TRUSTED_PROXIES` / `CSP_MODE` / `LOGIN_THROTTLE_ENABLED`. All are
  listed with their defaults in `.env.example`
- **Scripts and integrations** must call `/api/...` (the old root paths are
  gone), send only the fields an endpoint declares, and expect 201/204 from
  creates and deletes. Home Assistant needs `HOPPYBREW_HOME_ASSISTANT=true`
- **Behind a reverse proxy**: point it at the one app port and set
  `AUTH_COOKIE_SECURE=true` and `PRODUCTION=true` for an install reachable
  from the internet. See `docs/deployment/reverse-proxy.md`

## [1.1.1] - 2025-12-18

### Added
- Semantic-version tagging support for Docker images in CI

### Fixed
- Prioritize DockerHub and make GHCR optional in the image publish flow
- Corrected the inventory API endpoint in `IngredientLinkDialog`
- Fixed unterminated string literals in `products/index.vue`

## [1.1.0] - 2024-12-17

### Added
- **Ledger-based inventory system** with full transaction tracking
  - Stock items with computed balances from transactions
  - Purchase, usage, and adjustment recording
  - Shopping list with wanted→ordered→shipped→received workflow
  - Dashboard with low stock alerts and expiring soon items
  - Cost analytics per item and category
- Backend: SQLAlchemy models for stock_items, stock_transactions, wanted_items
- Backend: Pydantic schemas for all stock ledger entities
- Backend: API endpoints for stock CRUD, transactions, shopping list workflow
- Backend: Alembic migration 0014_add_stock_ledger
- Frontend: `useStockLedger` composable with full API integration
- Frontend: Shopping List page (`/inventory/shopping-list`) with order workflow
- Frontend: Stock Management page (`/inventory/stock`) with dashboard, items, transactions
- Frontend: Navigation buttons to inventory index
- Frontend: "Add to Shopping List" button on product detail page
- `VERSION` file for centralized version tracking
- `VERSIONING.md` documenting SemVer strategy

### Fixed
- Frontend: `useStockLedger` API calls now use `fetch` pattern instead of non-existent `$api` plugin

### Changed
- Reorganized repository structure for better clarity and maintainability
- Moved all CODEX_AGENT_* instruction files to `.agents/` directory
- Archived 40+ historical documentation files to `documents/archive/`
- Enhanced `.gitignore` with better patterns for build artifacts and temporary files
- Updated README with Project Structure section
- Updated SUMMARY.md to reflect cleaner documentation structure

### Removed
- Removed `scripts/` directory (moved outdated orchestration scripts to archive)
- Removed `documents/issues/` directory (moved templates to archive)
- Cleaned up 23+ redundant markdown files from root directory

## [1.0.0] - Initial Release

### Added or Changed
- Added this changelog :)
- Fixed typos in both templates
- Back to top links
- Added more "Built With" frameworks/libraries
- Changed table of contents to start collapsed
- Added checkboxes for major features on roadmap

### Removed

- Some packages/libraries from acknowledgements I no longer use