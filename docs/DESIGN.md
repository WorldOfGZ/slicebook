# Visual direction

Slicebook looks like a workbench: the printed object stands on a grey stage, in the colour of its
filament, and the interface stays quiet around it. Chosen by the maintainer in December 2026.

The values are in `frontend/src/styles/tokens.css`, the components in `/dev/ui`. Something this
page does not settle is a question for the maintainer: show options.

## The object comes first

- An object is shown as a matte render on the page itself, with its shadow: no card, no frame.
- Same angle and same light everywhere, so that a library looks consistent whatever it contains.
- While an object loads, its picture holds its place, with a percentage. Never an empty stage.
- The shadow on the ground does not change when the object turns, and nothing flickers: shadows on the
  object get softer when it stops, little by little.
- In a list, objects are at the same scale by default, with a scale bar. The reader can switch to
  fitted sizes.
- Black filament is drawn dark grey, so that it stays visible on the dark theme.

## Colour has a meaning

| Colour | Meaning | Never |
| --- | --- | --- |
| Yellow, `--action` | The main action of a screen, one at a time, and the current item | A text colour, or a warning |
| Red, `--change` | What changed between two versions | An error, a decoration |
| `--danger`, `--warning`, `--success` | States, always with words | Alone |
| Filament colours | The object and its swatch | The interface |

Everything else is grey. The yellow is the application's own: it does not follow the filament.

## Comparing two versions

- The object turns pale grey, because red would be lost on a red filament.
- Matter that was added is solid red. Matter that was removed is a transparent red ghost.
- Volumes, sizes and settings that changed are listed next to it: the picture is never the only
  source.
- The version just before is one click away. The older ones are behind an arrow at the end of that button, with their picture,
  their date and their comment. Chosen by the maintainer in December 2026, among three.
- The good version is a box to tick in a card of the details, with what it means under it. The card only comes with a second version.
  In the band, a small black check mark follows its number: the yellow bar is for the one on screen. Chosen by the
  maintainer in December 2026, among three.
- Always with an older version, so that solid red always means added. With only two versions, there is no arrow.

## Projects

- The title has a line of its own, so that a long one stays on it. The files and the main action stand
  at the left of the object, the file on screen at its
  right, its versions side by side below. A yellow bar marks the file, the plate and the version
  shown. The object takes all the width that is left.
- A list next to the object keeps its height whatever it holds, and scrolls. On a phone it unfolds.
- The journal of a project shows its last four prints, then a button with their number shows all of them. Four fill two columns
  as well as one.
- The files can be limited to one role, by a small list without outline next to their number. It only comes with a
  second role. Asked for by the maintainer in December 2026.
- What the whole project takes on the disks is next to that number, underlined like a cost: it opens what it is made of, with a
  line for the documents. Chosen by the maintainer in December 2026, among three.
- The role of a file is an icon before its name, and a filled square label under it: always the word as well. Both are
  grey, like the rest. Chosen by the maintainer in December 2026, among three.
- What a file holds, such as its plates and its objects, is in small outlined labels. Tags are filled
  and round, because they lead somewhere.
- In the page, a finger that goes sideways turns the object and any other scrolls. A tap gives the
  object the whole screen, where every gesture is for it.
- On a computer, the yellow button opens the file in a slicer, and its arrow holds the other slicers and the
  download. Where no slicer can open it, on a phone for example, adding a version is the main action.
  Chosen by the maintainer in December 2026.
- What a slicer needs to send its files here is in **My slicers**, and not among the API tokens, where nobody would look for it. The
  window shows the steps of one slicer at a time, in the words of that slicer, with the address and the key at the step that uses
  them. Chosen by the maintainer in December 2026.
- On a phone: title, object, file, versions, buttons, and the details after them.
- An object that has no colour of its own is shown in white filament until someone chooses one.
- In the library, an object comes before a photo, and a photo before the picture of a plate.
- A project without a picture shows the empty plate its object will stand on. Chosen by the
  maintainer in December 2026.
- Small photos are all cut to the same shape, 4:3. In its window, a photo that loses something shows whole, with a white
  frame over what is kept and a veil over the rest: the frame slides, along the only side that is cut. Neither zoom nor
  bands. Chosen by the maintainer in December 2026, among three.
- What is not done often is behind three dots, next to what it is about. Deleting asks, and says
  that the trash keeps it.
- The list of projects is limited and put in order by three small lists on one line under the title, two by two on a phone. The scale
  stays at the end of that line. A list with nothing to choose is not there. Chosen by the maintainer in December 2026, among three.
- Work that takes a while is one line: what it is about, how far it is, the button that stops it, and a thin bar under them. The
  same for files on their way, missing pictures, the check of the library and a printer at work.
- The status of a project is a list under its title, without a frame, like the one that limits its files. Whoever can only look reads
  it as a word.
- Under the object, the notes come before the prints: what one has to know comes before what was done. Asked for by the maintainer in
  December 2026.
- Files without a picture are a line in the menu of the projects, under the import that often brings them, with how many there are
  at its end. Nothing when none misses. Chosen by the maintainer in December 2026, among three.
- A file that is there already keeps its line in the window that sends it, with where the other one is. The button then says
  **Add anyway**. No question comes on top of the window. Chosen by the maintainer in December 2026, among three.
- Who designed a model, its licence and its page are one line under the description, and not a card. Chosen by the maintainer in December 2026,
  among three.
- What is to be printed is a second view of **Prints**, next to the journal, and not a page of the menu. Chosen by the maintainer in
  December 2026, among three. Its number of times is a field in the line, and what the whole list takes stands beside it.
- A label is its code on the left, as high as the paper allows, and four things on the right, the project in bold. Black on white in both
  themes. The words and the formats were chosen by the maintainer in December 2026.
- A complete object is a list like the one of a kit: how many, what, how much, then the total. Printed parts first, what is bought
  after them. Quantities are in a column of their own, so that they can be read from top to bottom. It stands on the page of the
  project, between the photos and the links. Chosen by the maintainer in December 2026, among three. It was a window at first,
  opened from the menu of the project and from the cost of a sliced file, and nobody found it.
- What a file is to one object is asked with four answers, one under the other, and not with a number that would have to be zero or a
  tenth. The two that need a number have it at the end of their line, already filled in, and nothing moves when the answer changes.
  Chosen by the maintainer in December 2026, among three.
- What is bought ready made stands in the drawers of a cabinet, one row for each category, as in a workshop. It is a second view of
  **Projects**, next to the title, and not a page of the menu. Chosen by the maintainer in December 2026, among three.
- The yellow button stands at the same place in two views of one page, beside them, and only its words change. On a phone, it is under the
  title in both. Asked for by the maintainer in December 2026.
- A drawer says in large what makes an item different from its neighbours, which is its size, and the rest of its name in small. What
  an item costs and who takes it are on a card beside the cabinet, or in a window on a small screen. The open drawer is pulled out
  and lighter, with a dark outline: the yellow stays on the main button.
- The pictures are thirteen drawings made by code, in the grey of metal in both themes. Their length and their width follow the size
  in the name, so that an M3 x 30 is longer than an M3 x 8. Categories are free: a new one gets a drawing from its words, and anyone can choose
  another. No photo, no upload. Approved by the maintainer in December 2026.
- Adding supplies to a project opens the same cabinet with a stepper in each drawer, and an underlined **Change** over it, as next to a category.
  A bar at the bottom counts what was chosen and what it costs, and its button is only there once there is something to add. The way to the
  whole list is next to **New item**, until something is chosen that leaving would lose.
- A new item starts with a drawing: people have several words for a nut, and one look for it. The categories that exist and the usual ones
  are tiles, and what is none of them is a line under them. A size then makes the name, which can still be written whole. Where to buy it
  again is folded. Chosen by the maintainer in December 2026, among three.
- What is left to print and to buy for a project is a page of its own, the build sheet, opened by a button at the top of the parts list. What is printed
  stands on the page with large pictures, and what is bought on a raised card beside it. A phone shows one of the two at a time. Chosen by the
  maintainer in December 2026, among three.
- A print to do is a numbered box: black with a white check once it is done. The name of a line that is finished goes from bold to muted, and the line
  stays where it is. The yellow is for the button that prints.
- On paper, that sheet is an illustrated one: a picture for each print, and the drawings of the items at their real size over a ruler. Black on white in
  both themes, and only the pictures and the filaments have a colour. Chosen by the maintainer in December 2026, among two.
- The old versions of a note are dates on the left and the text on the right, one above the other on a phone. The text is shown as
  it reads, and not as it was typed. Chosen by the maintainer in December 2026, among three.
- What is erased for good, or takes an access away, asks too, and says what goes and who can bring it back. The question
  names the thing, comes over the window it was asked from, and that window keeps what was typed. Its red button repeats the
  action, never "Yes" or "OK".
- For half a second, a window that opens ignores what is under the finger: the second tap of a double one neither answers a
  question nor closes it.
- What the same person can put back in one gesture does not ask: a question for everything is read by nobody. A choice that
  will erase something later says so next to it, before it is saved.

## Navigation

- Search is a bar at the top of every page on a computer, and a magnifier on a smaller screen, which
  opens the bar over the header. The first results come under it, with their pictures. Chosen by the maintainer in
  December 2026.
- A warning about the installation stays in the settings. It does not follow people from page to page.

## Filament

- Spools stand on shelves, one for each place that their manager knows, in its words. Without an integration
  that knows the spools, the page only holds what the prints used, from the first one that is written down. Chosen by the
  maintainer in December 2026, among three.
- Not everyone is tidy: a place is the same whatever its accents and capitals, a long shelf goes on under itself,
  and without any place the spools come by colour.
- What is left is seen on the spool, and written under it. Below 100 g, the weight takes the colour of a
  warning, and the card says it in words.
- What all names start with, such as the brand, is said once at the top.
- What was used has a view of its own beside the spools, **Statistics**, and not a summary under the shelves. What the page is
  narrowed to, an order or a period, is a list before the two views. Chosen by the maintainer in December 2026, among three.
- What gave something is in the colour of the text, what was lost is red and hatched: the colour is never the only
  difference. A column is thin, and only the highest one has its number. The others say theirs under the pointer, the finger
  or the keyboard, and always to a screen reader.
- A filament without a spool is called by its material, and by a word for its colour under it. The drawing of a spool takes that
  colour. A code such as `#F2B71C` is never shown.
- The bar of a filament has its colour, with an outline: white filament shows on a pale page, black filament on a dark one.
- A number that would mislead is not there: how long a spool lasts needs two months of prints, and a cost says for which
  weight it stands when some prints have none.
- The card of a spool says the rest: where another one of the same filament waits, and what it was used
  for. Nothing is changed here: spools are moved and corrected where they are managed, and a button on the
  card opens that page in another tab.
- What a filament printed well with is on the card of its spool, and as a sentence in the window that prints again when the file asks for something
  else. Chosen by the maintainer in December 2026, among three.
- A spool is chosen in a list that opens under its field, with its colours, what is left and its place. The likeliest come first. The
  search is only there from seven choices on, and the list keeps its height while someone types. On a phone, the keyboard waits for a
  finger on the search. Chosen by the maintainer in December 2026, among three. Everywhere else, a list of words stays the one of the
  browser.
- Spools are drawn beforehand in grey (`frontend/scripts/draw-spools.mjs`), and the browser puts the colour:
  a shelf costs nothing to a phone.
- A filament of several colours looks as it does on the spool: rings that melt into each other when one colour comes after the
  other, crisp stripes when they run side by side. Silk shines across its turns, what is translucent lets the spool show
  through, and what glows has no shade. Matte is how every spool is drawn. Chosen by the maintainer in December 2026, among three.
- A swatch and a bar follow the same rule: melted or striped, and never a finish, which would not show on so little. The card
  says in words what the drawing shows.

## Home

- On a computer, the projects in progress come first, six on one line that has the whole width. Many people leave everything in
  progress: it is the part that is always there, and nothing that comes and goes pushes it down.
- Under it, the printers at work have a line of their own, which is not there when none prints. Then comes what waits for an answer,
  and last the last prints and the last files, side by side. Asked for by the maintainer in December 2026: whatever comes and goes
  above them, these two start and end at the same height.
- With less than four projects and no print, the line of the projects would be half empty: the last files come up next to them.
- The titles of two columns are on the same line, with a button next to them or without.
- The order in the page is the order on the screen, on a phone as on a computer: a keyboard follows what is seen. What was chosen
  in a list stays when a tablet turns.
- On a phone, printers at work come above everything, for as long as they work, then the prints that they propose to
  write down. Those that wait, or do not answer, share one quiet line, which closes the page on a computer. Asked for by
  the maintainer in December 2026.
- A job that nobody recognises has one button next to it, to say which project it comes from. It asks nothing by itself, and
  only administrators read its name. Approved by the maintainer in December 2026.
- The files that wait for a project come after the prints to write down, one line each: what it is, where it would go, and one
  button. The place is chosen already, so that most lines take one click. **Sort all** is only there when every line is in
  sight: nobody sorts what they do not see. Three lines at most, and a button for the others. Without any file, the section is not there. Chosen by the
  maintainer in December 2026, among three.
- A line that was sorted stays, with a link to where the file went, until someone leaves the page.
- On a phone, the list of places has the whole width: what it says is long, and must be read. Where there is a little more room,
  the list and its button are together under the name.
- Next to a long name, the picture, the list and the button stay on its first lines. Nothing is centred on a text of several lines.
- On a phone, projects in progress come after that, then the last files. Prints come last. They are only there for those who
  write them down: nothing in the interface mentions them otherwise, except one button next to an object.
- A print takes one line there, like a file: its picture, how it went, when, and the colours of its spools. The journal has the same
  picture, and all the rest, on its page as on the one of a project. Chosen by the maintainer in December 2026, among three.
- A line leads to the top of the project, on the file it is about, and never to the middle of a page.
- The last files are there to go on with. They ask for nothing: a print is written down from the page of its project.
- A file that was printed says it in a card above its details: how it went, what was measured, how far that is from what the
  slicer expected, and the way to the journal. The card only exists for those files. Chosen by the maintainer in December
  2026, among three.
- What came before a good print is one more link in that card, with the number of tries. Its window hangs them on a thread in the order of time, a knot
  each, in the colour of the word next to it. What changed stands between two knots, written as in a comparison. It never says which change made the
  difference. Chosen by the maintainer in December 2026, among three.
- What a slicer announces is always called expected. A difference that the numbers on screen do not show is not told, and a
  print that failed gives no number.
- What failed on a plate is touched on a plan of it, seen from above. The list next to it has the same numbers. An object that failed is
  hatched and red, never red alone. From nine objects on, the plan is larger and takes the place of the list, which would be too long. What
  is lost is told under them, in grams then in money, and changes as they are touched. Chosen by the maintainer in December 2026, among
  three.
- What one object comes to and what was spent in all are side by side, in the same size: neither is hidden behind the other. A bar
  under them tells what was lost. Chosen by the maintainer in December 2026, among three.
- Prints of the same file that went well are one line, with one button for all of them. What went wrong stays apart: it has something
  to say. Chosen by the maintainer in December 2026, among three.
- Writing a print down starts with the result. Everything the file already says is folded, with a
  summary in sight. What the printer remembers is one button away, next to the photo: the list opens under it, and closes on the
  choice.

## Printing again

- One window has all the answers, in the order of the questions: which file, how it went, with which spool, with which settings,
  how long and how much. It is reached from the page of the project, and nothing has to be done in it. Chosen by the maintainer
  in December 2026, among three.
- What is left on a spool is a bar: in black what the print takes, in the colour of the filament what stays. The verdict is
  under it in words, then the numbers. A spool that is too light is a warning that names another one, never a refusal.
- Its yellow button gives the file, or opens it in a slicer. On a phone, it comes first.

## Print settings

- Four settings stand in a card of the details: layer, walls, infill, supports. Always these, with a dash when the file does not
  tell, so that the eye knows where to look. The others are one click away, in a window by groups, like the details of a cost.
  Chosen by the maintainer in December 2026, among three.
- A small filled label marks what departs from the profile. It is not red: red is for what changed between two versions.
- A comparison only shows the settings that change, the old value struck through before the new one, then says that the others are
  the same. It never says so without having looked at all of them.
- Settings that have no word of ours keep the name that the slicer gives them, in the font of code, folded or at the end.

## Costs

- A file shows its cost and, for those who sell, its price: two figures in its details. **See the details** opens a window
  with every amount, and under each one the numbers that it comes from. Chosen by the maintainer in December 2026, among
  three.
- Costs come first, the sale next to them, and below them on a phone. They are never added up in one list.
- Without a margin nor a tax, there is no sale anywhere.
- Lists only show the cost, with the word in front of it. It is underlined, and opens the same window: no amount of a print is without
  its reasons. Asked for by the maintainer in December 2026.
- What a project cost stands in a card above its prints: the total, then a bar shared between what came out well, in black, and
  what did not, in the colour of a danger, each with its amount and its words. Without anything lost, there is no bar. What
  could not be counted is said. Chosen by the maintainer in December 2026, among three.
- A number that says "none" says why under it, and what to do about it is a link right there: the parts that are missing, the prints
  without a cost.
- What a printer costs is with the printer, in the settings: a window for each one, what links it on one column and its prices
  on two, with what an hour comes to while one types. Chosen by the maintainer in December 2026, among three.
- The filament has one line for each colour, with its own price and a small square of the colour. Where a price comes from is
  only said when it is not the one of the spool.
- The price of each material is at the bottom of the settings of Cost, on the columns of the fields above. What the spools say
  is written there like a value, not in a field: there is nothing to type. Chosen by the maintainer in December 2026, among
  three.
- A price that looks wrong is a warning next to what it changes, never a refusal: the cost is shown all the same.
- A price that nobody typed is said to be the usual one, in the grey of a detail. One that was typed is written in full.

## Public page

- What a visitor sees: the title, the object, the files. Notes and photos come after. One yellow
  button, to download everything.
- No sign-in, no menu, no banner: only a discreet line at the bottom names Slicebook.
- The page follows the language and the theme of the browser, since it remembers nothing.
- The window that creates a link says what is shown and what never is, before the button.
- Without an HTTPS address, the page's own or the one in the settings, the button that shares is greyed, and answers with the reason. It does not refuse: a
  home may have nothing else.
- Until an administrator allows public links, the same button is greyed too, and answers with the reason: a link to the setting for
  administrators, who to ask for the others. Allowing opens a window, because it says what it means and asks who to contact. Stopping
  is immediate, on its line. Chosen by the maintainer in December 2026.

## New versions

- A label at the top of the pages, in the settings on a phone, tells administrators that a version can be
  installed, or what the last update brought. It goes away once it was read, on every device of that person, and no window
  opens by itself.
- The window has the band of versions of a project, with the same yellow bar. Chosen by the maintainer in
  December 2026, among three.
- What has to be done before the update comes first, in the colour of a danger and in words, whichever
  version it comes from.

## Offline

- When Slicebook cannot be reached, the empty plate takes the whole screen, with one yellow button to try again. Nothing stands on
  it, because nothing is kept. Chosen by the maintainer in December 2026, among three.
- It covers an open page too, menu and windows included. Nothing old stays in sight, and nothing that was typed is lost.
- It goes away by itself. The button only moves for who presses it.
- Installing is one line of the settings. No band and no window ever offers it.

## Before signing in

- Installation, sign-in and one-time links show one printed object next to the form: above it on a
  phone or a tablet held upright, beside it everywhere else. The form always keeps the focus.
- That object is always the same demonstration one. Whoever opens the page has not proved who they
  are: nothing of the instance may appear there.
- Every screen is checked from a small phone (320 px) to a wide monitor (2560 px), upright and
  sideways.

## Settings

- One line per setting: its name, its value, and the button that changes it. The page tells the
  state of things at a glance.
- What one rarely needs goes in the menu next to the title of the page, such as the trash and the import on the list of
  projects. Chosen by the maintainer in December 2026: a link below the list was too much in sight.
- A form opens in a window, one at a time. A short choice such as the language stays on its line.
- A click next to a window closes it when there is only something to read. A form stays, whatever was typed: the
  cross and Escape close it, and ask first when that would stop files on their way.
- A note gets the wide window: its text and what it becomes are side by side from 64rem, one or the other below.
  Its buttons are above the text, in its frame. They only write Markdown: nothing is hidden from those who know it.
- What needs an explanation gets a help button, not a paragraph.
- The logs are for reading closely: one line under the other whatever the width, the time and how serious it is first, and
  the details in the letters of a machine. They are in English in every language, because they are made to be shown.
- What leaves the application is seen first, whole, in the window that gives it.
- Fields side by side share their lines (`UiFieldGroups`): label, field and hint start at the same height in every column, however long
  a label or a hint is. Asked for by the maintainer in December 2026.
- What costs and what sells are two groups, side by side when there is room, with an example that follows what is typed.
- The copy of the database and the check of the library share a page of their own: what it is, its button at the end of the title,
  and how the last one went. Chosen by the maintainer in December 2026, among three.
- An integration that does not work says why on its line, and in its window, which stays open. It is never
  switched off by itself.
- **About** is the last entry, for every account: one line per subject, and how to support the project below. It is the only place that
  speaks of a donation. No window, band nor label ever asks for one. Chosen by the maintainer in December 2026.

## Wide screens

- A page takes the width of the screen. Asked for by the maintainer in December 2026.
- Room is for showing more, never for a zoom: text and buttons keep their size. Decided by the maintainer in
  December 2026.
- Objects share the width, and a few of them only grow so far. Lists and settings go in as many
  columns as there is room for: a line keeps its button close to its name.
- On the Filament page, the card stands next to the shelves from 112rem. Below, it opens over them.
  Nothing is chosen for people when they arrive: that place says which spools run out until they click.
- A text to read stays under 44rem, a form under 24rem. In a window, a form takes the whole width.

## Type and shape

- One family, Archivo, served by the application (licence in `/licenses/archivo.txt`). Titles of
  screens are wide and tight. The rest is plain.
- Buttons are pills without outline. Fields keep an outline, which shows where to write.
- The scroll bar of a window has no track and stops before the round corners. It never cuts them.
- Surfaces differ by their grey. No shadow except under an object, no gradient, no glass effect.
- Sentences start with a capital and nothing is written all in capitals. No emoji.
