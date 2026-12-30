# 0048 - What is bought is one list for all projects

Accepted, 2026-12-26. Completes [ADR 0035](0035-a-complete-object.md), where each project had a list of its own.
Completed by [ADR 0052](0052-nothing-crosses-from-one-project-to-another.md).

## Context

The same screw was typed in ten projects, with ten prices. When the price changed, each project had to be corrected. Nobody could
write where it is bought, nor find which projects need it. The names were proposed from one project to the other, and that was all.

## Decision

- **An article is described once**: a name, a category, a reference, a link, and the price that was paid for a pack of so many. A project
  only says which ones an object takes, and how many. Changing a price changes the cost of every project that takes it.
- **A name is there once.** Capitals, accents and spaces do not make another one: "M3x12" is "M3 x 12". The server refuses the second one.
- **Everyone with an account sees the list and its prices**, and all but those who can only view change it. An article says which
  projects take it, among those that the reader sees. Of the others it only says how many.
- **An article that a project takes cannot be deleted**, and the answer says so. One that nobody takes goes for good, without the trash: nothing
  depends on it. A line that comes back from the trash finds its article, or describes it again.
- **Categories are words of the people who use it**, and not a list of ours. A category is made with its first article and goes with its
  last one. The usual ones are proposed, one for each drawing that no category has yet. They are in the language files, and nowhere in the
  database until someone takes one.
- **An article is described by its drawing first**, then by its size. The category was a field that takes any word, and nobody could guess what it
  expected. It is not read in the name either: the same nut has several names in one language. The name is made of the size and of the word that
  the other articles of the category have, or else of the usual one, and can always be written whole.
- **A drawing comes from the category, and the size from the name.** There are thirteen drawings, drawn by code, and no picture to look for or
  to send. A new category gets one from its words, in English or in French, and anyone can choose another one.
- **There is still no stock.** Nothing is counted down.
- **It is not one more tab.** It is a second view of **Projects**. It was only there from the first article on, and nobody found it: it is now
  always there, and the window that adds articles to a project leads to it.
- `_slicebook.json` says all that is known of each article, so that an export is whole. Its format becomes 3, which an older Slicebook refuses
  instead of losing the rest. An import finds the articles by their names. What is known here wins, except for a price that nobody gave.

## Consequences

- The update gathers the lines that have the same name. The last price that someone typed becomes the one of all of them, so the cost
  of some projects changes.
- What was typed in a project that few people see is now read by every account: its name and its price, never the project. The changelog
  and the page about privacy say so.
- `POST /projects/{id}/hardware` still takes a name and a price, for the scripts that use it. The price is the one of the article, thus of
  every project. `PUT` on a line takes another article, and does not rename the one that was there.
- Two requests could describe the same article at once. One lock for the whole list prevents it, always taken after the one of the project.
- Going back to 0.4 with a downgrade of the database gives each line its name and its price again. References, links and categories are lost.

## Alternatives

- **A list for each project, copied from a common one**: no surprise on a cost, but ten prices to correct again.
- **A list for each account**: two people who work on the same project would not see the same cost.
- **Merging names that look alike**: "M3 x 12 screw" and "M3 x 12 hex" may be two things. Only the writing of a name is ignored.
- **Photos of the articles**: one more thing to look for, to clean and to keep, for screws that all look the same.
- **A fixed list of categories**: it would never have the one that someone needs.
- **A catalogue that is there from the start**, translated: hundreds of articles that nobody has, without a price, and in the language of the day
  when they were made. The usual sizes are proposed instead, while one describes an article.
