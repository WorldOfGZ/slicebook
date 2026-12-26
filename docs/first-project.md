# Your first project

From an empty instance to a project that someone else can open. You need an STL, a 3MF or any other file of an
object, and Slicebook [installed](install.md). Nothing at hand? Take the [examples](examples/README.md).

## Step 1: Create the project

On the home page, choose **New project**. Give a title, and if you like a description: what it is for, how to
print it. Then **Create the project**.

A project is one object, or a few that go together: a shelf bracket, a lamp, a box with its lid.

## Step 2: Add its files

Choose **Add files**, or drop them anywhere on the page, then **Send**. Everything that you need to print again has
its place: the source (STEP, FreeCAD, Fusion...), the mesh (STL, 3MF, OBJ), and what your slicer made (G-code, 3MF).

The object appears on the stage. Drag to turn it, use the wheel or two fingers to zoom. On a phone, tap it to give
it the whole screen.

![The page of a project: its files at the left, the object in the middle, what is known about it at the right, and its three versions below](images/project.webp)

## Step 3: Add a version

You changed the object? On its page, choose **Add a version** and pick the new file. Say what changed in
**Comment**: it is what you will look for in six months. Then **Send**.

![The window that adds a version: arm_v4_final.stl becomes a new version of arm.stl](images/add-version.webp)

- The old version is never overwritten. Both are listed below the object.
- The name does not matter: `arm_v2_final.stl` can become version 2 of `arm.stl`.
- Under the name of the file, **Compared with v1** shows what was added and removed. Later, the arrow at its end lets you pick
  any older version.

![Version 3 compared with version 2: two side ribs were added, in red, and the one in the middle is gone](images/comparison.webp)

## Step 4: Send it to someone

A public link opens the project in any browser, without an account.

1. On the page of the project, choose **Share**. The first time, it asks an administrator to
   [allow public sharing](sharing.md#allow-it-once): if that is you, it takes you there.
2. Check **What is shared**: the whole project, or a single version.
3. Choose how long it works, then **Create the link**.
4. Copy the link: it is shown only once.

![The window that creates a public link: what is shared, and for how long](images/share.webp)

**Over plain HTTP, a window explains something first.** The link then only works on your network, for someone at home
for example: choose **Share on my network**. For someone elsewhere, set up [HTTPS](proxy.md) and give the
**Public address** in **Settings > Server**.

To see what a visitor sees, open the link in a private window. They get your files without the name of your
account, the folders of your computer or the address of your printer. [Sharing](sharing.md) says the rest.

![What a visitor sees: the object, the files to download, the notes and the links](images/visitor.webp)

## What next

- Bring years of folders at once: [import them](library.md#import-folders).
- Invite someone to work with you: [Accounts](accounts.md).
- Write down what you print, if you want to: [Prints](printing.md).
- Before you rely on it: [back up](backup.md).
