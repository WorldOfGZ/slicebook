"""Projects and what they contain."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from slicebook.metadata.details import Details, Plate
from slicebook.models import (
    Analysis,
    Cause,
    FileRole,
    ProjectRole,
    ProjectStatus,
    Result,
    TrashKind,
)
from slicebook.schemas.accounts import Username
from slicebook.schemas.filament import FilamentLook
from slicebook.schemas.shapes import Color, Picture, Shape, Side
from slicebook.services.articles import MOST
from slicebook.services.prints import EARLIEST, LATEST

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Caption = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Content = Annotated[str, StringConstraints(max_length=200_000)]
# Longer than what is kept: the server cuts names itself, so that no file is refused for that.
FileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
# Nothing that a click could run, such as javascript:.
Url = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^https?://[^\s]+$")
]
# The same, or nothing.
Origin = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^(https?://[^\s]+)?$")
]
Designer = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
License = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]

Tags = Annotated[
    list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]],
    Field(max_length=20),
]


class NewProject(BaseModel):
    """Create a project."""

    title: Title
    description: Description = ""
    status: ProjectStatus = ProjectStatus.ACTIVE
    tags: Tags = []
    designer: Designer = ""
    license: License = ""
    origin: Origin = ""


class ProjectUpdate(BaseModel):
    """Change a project. What is absent stays as it is."""

    title: Title | None = None
    description: Description | None = None
    status: ProjectStatus | None = None
    tags: Tags | None = None
    designer: Designer | None = Field(default=None, description="Empty to forget it")
    license: License | None = Field(default=None, description="Empty to forget it")
    origin: Origin | None = Field(default=None, description="Empty to forget it")


class CreditProposal(BaseModel):
    """What a file says of who designed its model. Nothing of it is kept."""

    model_config = ConfigDict(from_attributes=True)

    file: str = Field(description="The name of the file that says it")
    designer: str
    license: str


class ProjectCover(BaseModel):
    """Choose what stands for a project in lists."""

    item_id: uuid.UUID | None = Field(
        description="A file or a photo of the project. Null for its first object"
    )


type Framing = Annotated[
    int,
    Field(
        ge=0,
        le=100,
        description="What small pictures show of a photo that they cut: from its top or its left "
        "(0) to its other end (100)",
    ),
]


class ProjectSummary(BaseModel):
    """A project in a list."""

    id: uuid.UUID
    title: str
    status: ProjectStatus
    role: ProjectRole = Field(description="What the caller may do in it")
    tags: list[str]
    created_at: datetime
    updated_at: datetime
    files: int
    version: int | None = Field(
        description="The good version, or the last one, when the project has a single file"
    )
    cover: uuid.UUID | None = Field(description="A photo that stands for it, without an object")
    cover_framing: Framing = Field(description="The framing of that photo")
    object: ObjectPicture | None = Field(description="The object that stands for it")


class ObjectPicture(BaseModel):
    """Where the picture of an object is. A plate has no known scale."""

    file_id: uuid.UUID
    number: int
    plate: int | None
    picture: Picture | None


class ProjectSize(BaseModel):
    """What a project takes on the disks, in bytes. What it has in the trash is not in it."""

    model_config = ConfigDict(from_attributes=True)

    total: int
    files: int = Field(description="The version that stands for each file, documents apart")
    documents: int = Field(description="The same for the files whose role is `other`")
    other_versions: int = Field(description="The other versions of all the files")
    photos: int
    notes: int
    pictures: int = Field(description="What Slicebook drew or copied to show the rest faster")


class Member(BaseModel):
    """Someone who can see a project."""

    user_id: uuid.UUID
    username: str
    role: ProjectRole


class NewMember(BaseModel):
    """Let someone in, or change what they may do."""

    username: Username
    role: ProjectRole


class Version(BaseModel):
    """A version of a file. Its content never changes."""

    number: int
    size: int = Field(description="In bytes")
    sha256: str
    comment: str
    sent_as: str | None = Field(
        description="The name it was sent with, when it is not the one of the file"
    )
    created_at: datetime
    author: str | None = Field(description="Null when the account was deleted")
    analysis: Analysis
    details: Details | None = Field(description="What a sliced file says about itself")
    shape: Shape | None = Field(description="Null until a browser showed the object once")
    picture: Picture | None
    side: int = Field(description="The side that is down when it is shown. 0 is as in the file")
    cost: Cost | None = Field(description="For a sliced file, when the integration is on")
    light: list[int] = Field(
        description="Plates that have a light copy, for the screen. 0 is the whole object"
    )
    sources: list[Source] = Field(description="What it was made from")


class Source(BaseModel):
    """A version that another one was made from."""

    file_id: uuid.UUID
    number: int


class Sources(BaseModel):
    """Say what a version was made from."""

    sources: list[Source] = Field(max_length=200)


type Quantity = Annotated[int, Field(ge=0, le=999)]
type Yields = Annotated[int, Field(ge=1, le=999)]


class File(BaseModel):
    """A file and its versions, the oldest first."""

    id: uuid.UUID
    name: str
    role: FileRole
    color: str | None = Field(description="Colour of the filament, as #rrggbb, when chosen")
    cleaned: bool = Field(description="Whether public links give it without personal data")
    good: int | None = Field(
        description="The version that someone chose to share and to print. Null: the last one"
    )
    quantity: int = Field(
        description="How many of it make one complete object. 0: it is not a part of it"
    )
    yields: int = Field(
        description="How many complete objects one print of it makes. More than 1 only when "
        "the quantity is 1"
    )
    versions: list[Version]


class FileUpdate(BaseModel):
    """Rename a file, correct its role, or say how many of it an object takes."""

    name: FileName | None = None
    role: FileRole | None = None
    quantity: Quantity | None = None
    yields: Yields | None = Field(
        default=None, description="More than 1 puts the quantity back to 1, and the reverse"
    )

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        if (self.yields or 1) > 1 and self.quantity not in {None, 1}:
            raise ValueError("an object takes several of a file, or a file makes several objects")
        return self


class FileColor(BaseModel):
    """Choose the colour of the filament."""

    color: Color | None


class GoodVersion(BaseModel):
    """Choose the version to share and to print."""

    number: int | None = Field(description="Null to go back to the last one")


class VersionSide(BaseModel):
    """Lay the object of a version on another side."""

    side: Side = Field(description="0 is as in the file")


class NewUpload(BaseModel):
    """Announce a file that will come in pieces."""

    size: int = Field(ge=1, description="In bytes")


class UploadState(BaseModel):
    """How far an upload is."""

    id: uuid.UUID
    size: int
    received: int = Field(description="Where the next piece starts")


class Handover(BaseModel):
    """Where a slicer can fetch a version."""

    path: str = Field(
        description="To put after the address of the server. Anyone who has it can use it"
    )
    until: datetime


class NewVersion(BaseModel):
    """Turn a complete upload into a version."""

    upload_id: uuid.UUID
    name: FileName = Field(description="Characters that some systems refuse are replaced")
    file_id: uuid.UUID | None = Field(
        default=None,
        description="File that gets the version. Without it, the one with the same name, or a "
        "new file",
    )
    comment: Comment = ""


class NewWaitingFile(BaseModel):
    """Keep a complete upload until it gets a project."""

    upload_id: uuid.UUID
    name: FileName = Field(description="Characters that some systems refuse are replaced")


class Place(BaseModel):
    """A project, and a file of it."""

    project_id: uuid.UUID
    project: str = Field(description="Its title")
    file_id: uuid.UUID | None = Field(description="Null for a file that would be a new one")
    file: str | None = Field(description="The name of that file")
    number: int | None = Field(description="The version, or the one that it would become")
    mine: bool = Field(
        description="Whether the caller made this project. What goes to the one of someone else "
        "can be read by people that the caller did not choose"
    )


class WaitingFileView(BaseModel):
    """A file that has no project yet. Only who sent it sees it."""

    id: uuid.UUID
    name: str
    size: int = Field(description="In bytes")
    created_at: datetime
    analysis: Analysis
    picture: Picture | None = Field(description="Null until a browser drew the object")
    plate: int | None = Field(description="For a sliced file, the first plate with a picture")
    known: Place | None = Field(description="Where the same content is already")
    places: list[Place] = Field(
        description="Where its name leads. With several, none is more likely than the others"
    )
    title: str = Field(description="For a new project that would start with it")


class Sorting(BaseModel):
    """Say where a waiting file goes: in a project that is there, or in a new one."""

    project_id: uuid.UUID | None = Field(
        default=None, description="Null for a new project, which gets ``title``"
    )
    file_id: uuid.UUID | None = Field(
        default=None,
        description="File that gets it as a version. Without it, the one with the same name, or a "
        "new file",
    )
    title: Title | None = Field(
        default=None, description="Of the new project. Without it, the name of the file gives one"
    )

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        if self.project_id is None and self.file_id is not None:
            raise ValueError("A file is in a project: say which one")
        if self.project_id is not None and self.title is not None:
            raise ValueError("The title is for a new project")
        return self


class VersionUpdate(BaseModel):
    """Say what a version is about."""

    comment: Comment


class NewPhoto(BaseModel):
    """Turn a complete upload into a photo."""

    upload_id: uuid.UUID
    caption: Caption = ""
    print_id: uuid.UUID | None = Field(default=None, description="The print it shows")


class Photo(BaseModel):
    """A photo, without its metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    caption: str
    width: int
    height: int
    framing: Framing
    print_id: uuid.UUID | None = Field(description="The print it shows")


class PhotoUpdate(BaseModel):
    """Change the caption of a photo, or its framing. What is left out stays as it is."""

    caption: Caption | None = None
    framing: Framing | None = None


class NewNote(BaseModel):
    """Write a note."""

    title: Title
    content: Content = Field(default="", description="Markdown")


class NoteUpdate(NewNote):
    """Replace a note."""

    revision: int = Field(description="Revision that was read. Refused if the note changed since")


class Note(BaseModel):
    """A Markdown note."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    content: str
    revision: int
    updated_at: datetime
    older: int = Field(default=0, description="How many older texts are kept")


class OldNote(BaseModel):
    """What a note said before a change."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    content: str
    written_at: datetime


class NewProjectLink(BaseModel):
    """Keep an address."""

    title: Title
    url: Url


class ProjectLink(BaseModel):
    """An address kept with a project. The server never visits it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    url: str


type HowMany = Annotated[int, Field(ge=1, le=MOST)]


class NewHardware(BaseModel):
    """Something bought ready made for the object, by its name."""

    name: Title = Field(description="The one of an article, which is made when there is none")
    quantity: HowMany
    price: float | None = Field(
        default=None,
        ge=0,
        le=100_000,
        description="Of one, in the currency of the costs. It becomes the price of the article "
        "for every project. Null leaves the one that it has",
    )


class NeededArticle(BaseModel):
    """An article of the list, that an object takes."""

    article_id: uuid.UUID
    quantity: HowMany


class HardwareCount(BaseModel):
    """How many of an article an object takes."""

    quantity: HowMany


class Hardware(BaseModel):
    """One line of the hardware of an object: how many of an article, and what is known of it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    article_id: uuid.UUID
    name: str
    quantity: int
    price: float | None = Field(description="Of one, in the currency of the costs")
    reference: str
    link: str = Field(description="Where it is bought. The server never visits it")


class KnownHardware(BaseModel):
    """An article, and the price of one. GET /articles says more of it."""

    name: str
    price: float | None


class CountedFile(BaseModel):
    """A sliced file, as many times as an object takes it."""

    file_id: uuid.UUID
    number: int = Field(description="The version that counts: the good one, or the last")
    seconds: int
    grams: float
    total: float | None = Field(description="What it costs. Null when nobody can say")


class Complete(BaseModel):
    """What it takes to make an object with all its parts."""

    files: list[CountedFile]
    hardware: float | None = Field(
        description="What the hardware costs. Null when nothing has a price"
    )
    total: float | None = Field(
        description="What all of it costs. Null while no integration works costs out"
    )
    price: float | None = Field(
        description="What it would sell for, tax included. Null when neither a margin nor a tax is "
        "set"
    )
    currency: str | None = Field(
        description="Null while no integration works costs out: nobody asks for a price then"
    )


class ChosenSpool(BaseModel):
    """A spool that a print used."""

    id: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    grams: float = Field(gt=0, le=100_000)


class UsedSpool(BaseModel):
    """A spool that a print used, with what was known of it."""

    id: str = Field(
        description="Empty when it cannot be changed: imported, or known by another integration "
        "than the one that is switched on"
    )
    source: str | None = Field(
        description="The name of the integration that knows it. Null when imported"
    )
    name: str
    material: str | None
    color: str | None
    look: FilamentLook | None = Field(description="Null when it is one plain colour")
    grams: float


class Sale(BaseModel):
    """What it would sell for."""

    price: float = Field(description="Tax included")
    before_tax: float = Field(description="The cost and the margin")
    margin: float
    tax: float


class FilamentCost(BaseModel):
    """What one filament of a print costs."""

    name: str | None = Field(description="Of its spool. Null when none is known for it")
    material: str | None
    color: str | None = Field(description="As #rrggbb")
    look: FilamentLook | None = Field(
        default=None, description="Of its spool. Null when it is one plain colour"
    )
    grams: float
    price_per_kg: float
    price: float
    price_of: Literal["spool", "spools", "material", "usual"] = Field(
        description="Whose price it is: its spool, the other spools of its material, what the "
        "settings say of its material, or of all the others"
    )
    zero_price: bool = Field(
        description="Whether its spool is given as worth nothing: the price is then the one of "
        "the filament that it is a spool of"
    )


class Cost(BaseModel):
    """What a print costs, and why."""

    total: float = Field(description="Without margin nor tax")
    currency: str
    parts: dict[str, float] = Field(
        description="Adds up to the total: filament, electricity, machine, preparation, failures"
    )
    basis: dict[str, float] = Field(
        description="The numbers it was worked out with, such as grams, filament_price or margin"
    )
    sale: Sale | None = Field(description="Null when neither a margin nor a tax is set")
    filaments: list[FilamentCost] = Field(
        default=[],
        description="Adds up to the filament of ``parts``. Empty when it was not told apart, as "
        "for the prints written down before v0.3",
    )
    printer: str | None = Field(
        default=None, description="The printer whose own prices were used, if any"
    )


class NewPrint(BaseModel):
    """Write a print down. Only the result is needed."""

    result: Result
    cause: Cause | None = None
    printed_at: AwareDatetime | None = Field(
        default=None, ge=EARLIEST, le=LATEST, description="Now, when absent"
    )
    version: Source | None = Field(default=None, description="What was printed")
    plate: int | None = Field(default=None, ge=1, le=1000)
    printer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    seconds: int | None = Field(default=None, ge=1, le=10_000_000)
    grams: float | None = Field(default=None, gt=0, le=100_000)
    spools: list[ChosenSpool] | None = Field(
        default=None,
        max_length=32,
        description="Absent, or when no integration knows spools: they stay as they are",
    )
    failed_pieces: list[Annotated[str, StringConstraints(max_length=200)]] = Field(
        default=[],
        max_length=200,
        description="Of a partial print, the ``label`` of the objects that failed",
    )
    lost: float | None = Field(
        default=None,
        ge=0,
        le=100_000,
        description="Of a partial print, how much of ``grams`` gave nothing. When absent, all of "
        "it counts as lost",
    )
    offer: uuid.UUID | None = Field(
        default=None, description="The offer of a printer that this print answers"
    )
    notes: Description = ""


class FailedPiece(BaseModel):
    """An object that failed, on a plate whose others are good."""

    label: str
    name: str


class Print(BaseModel):
    """A print that someone wrote down."""

    id: uuid.UUID
    printed_at: datetime
    result: Result
    cause: Cause | None
    version: Source | None = Field(description="Null when none was given, or when it is gone")
    file_name: str | None = Field(description="Stays when the version is gone, like the number")
    number: int | None
    plate: int | None
    printer: str
    seconds: int | None
    grams: float | None
    spools: list[UsedSpool]
    failed_pieces: list[FailedPiece] = Field(
        description="Of a partial print. Their names stay when the version is gone"
    )
    lost: float | None = Field(description="Of a partial print, in grams. Null when nobody said it")
    cost: Cost | None = Field(description="With the prices of the day it was written down")
    lost_cost: float | None = Field(
        description="What of the cost gave nothing: all of it when a print failed, or when nobody "
        "said how much is lost"
    )
    notes: str
    author: str | None
    photos: list[uuid.UUID]


class PrintInProject(BaseModel):
    """A print, and where it was written down."""

    project_id: uuid.UUID
    project: str
    editable: bool = Field(description="Whether the caller may correct it")
    object: ObjectPicture | None = Field(description="What was printed, while it is there")
    print: Print


type Copies = Annotated[int, Field(ge=1, le=99)]


class NewPlanned(BaseModel):
    """Put a version on the list of what is to be printed."""

    version: Source
    plate: int | None = Field(
        default=None, ge=1, le=1000, description="Only needed when the version has several"
    )
    copies: Copies = 1


class PlannedUpdate(BaseModel):
    """Say how many times it is still to be printed."""

    copies: Copies


class Planned(BaseModel):
    """What someone wants to print, and how many times. It goes down with each good print."""

    id: uuid.UUID
    version: Source
    plate: int | None = Field(description="Null when the version has only one")
    copies: int


class PlannedInProject(Planned):
    """A line of the list, with what it takes to print it once."""

    project_id: uuid.UUID
    project: str
    editable: bool = Field(description="Whether the caller may change it")
    file_name: str
    good: int | None = Field(
        description="The version that someone chose to print, when it is another one"
    )
    object: ObjectPicture | None
    takes: Plate | None = Field(description="What the file says of this plate, once it is sliced")
    last: Print | None = Field(description="How it went the last time, a good print first")


class Amount(BaseModel):
    """Filament, and how much of it gave nothing."""

    grams: float
    lost: float = Field(description="Of these grams, as in the prints")


class UseStep(Amount):
    """What was used from a moment to the next step."""

    start: datetime


class UseOfMaterial(Amount):
    """What was used of a material."""

    material: str | None


class UseOfFilament(UseOfMaterial):
    """What was used of a filament, from one spool or from several that are the same."""

    name: str | None = Field(description="Of its spools. Null when no spool was chosen")
    color: str | None = Field(description="As #rrggbb")
    look: FilamentLook | None = Field(description="Null when it is one plain colour")


class FilamentPaid(BaseModel):
    """What the filament of the prints whose cost is known cost."""

    currency: str = Field(description="The last one: others are left out")
    grams: float = Field(description="What it is the price of")
    price: float
    lost: float = Field(description="Of this price, what gave nothing")


class FilamentUse(BaseModel):
    """The filament that prints used."""

    first: datetime | None = Field(
        description="The first print that says what it used, whatever the time asked about"
    )
    prints: int
    silent: int = Field(description="The prints that do not say what they used: not counted")
    total: Amount
    paid: FilamentPaid | None = Field(
        description="Null when no cost is known, or for a single spool"
    )
    steps: list[UseStep]
    filaments: list[UseOfFilament] = Field(description="The most used first")
    materials: list[UseOfMaterial] = Field(description="The most used first")


class WorkedSettings(BaseModel):
    """Settings that a filament printed well with, and the last print that says so."""

    model_config = ConfigDict(from_attributes=True)

    printer: str | None = Field(description="As the sliced file names it")
    nozzle: int = Field(description="In degrees Celsius")
    bed: int | None = Field(description="In degrees Celsius. 0 when it is not heated")
    surface: str | None = Field(description="Of the bed, in the words of `Slicing.bed`")
    prints: int = Field(description="How many good prints had them")
    profile: str | None = Field(description="Of the filament, in the last one")
    printed_at: datetime
    project_id: uuid.UUID
    project: str


class RecentFile(BaseModel):
    """The last version of a file that changed lately."""

    project_id: uuid.UUID
    project: str
    file_id: uuid.UUID
    name: str
    role: FileRole
    number: int
    comment: str
    created_at: datetime
    object: ObjectPicture | None
    cost: Cost | None = Field(description="For a sliced file, when the integration is on")


class UndrawnFile(BaseModel):
    """A file that has a shape and no picture: what a browser needs to draw it."""

    project_id: uuid.UUID
    project: str
    file_id: uuid.UUID
    name: str
    number: int = Field(description="The version that stands for the file")
    size: int
    color: str | None
    side: int
    plate: int | None = Field(description="The first plate, when the file has several")
    light: bool = Field(description="Whether there is a light copy of it")


class MissingPart(BaseModel):
    """A part of an object that no print made yet."""

    model_config = ConfigDict(from_attributes=True)

    name: str | None = Field(description="Null when the objects of its plate are not told apart")
    file: str = Field(description="The name of the file that makes it")
    plate: int | None = Field(description="For a part without a name, when its file has several")


class Made(BaseModel):
    """What the prints of a project gave."""

    model_config = ConfigDict(from_attributes=True)

    objects: int = Field(description="How many are complete, with each of their parts")
    each: float | None = Field(
        description="What one came to, among the prints that have a cost in this currency: all "
        "that was spent for them, what failed included, without the parts that wait for others, "
        "nor the hardware. Null while those prints do not make a complete one"
    )
    currency: str
    missing: list[MissingPart] = Field(
        description="What the first object still needs. Empty once there is one"
    )


class ProjectView(BaseModel):
    """A project with everything it contains."""

    id: uuid.UUID
    title: str
    description: str
    status: ProjectStatus
    role: ProjectRole = Field(description="What the caller may do in it")
    tags: list[str]
    designer: str = Field(description="Who designed the model. Empty when nobody wrote it")
    license: str = Field(description="As people write it, such as CC BY 4.0, or `reserved`")
    origin: str = Field(description="The page that the model comes from. Empty without one")
    cover: uuid.UUID | None = Field(
        description="The file or the photo chosen to stand for it. Null for its first object"
    )
    folder: str | None = Field(
        description="Name of its folder in the library, for administrators only: its number tells "
        "that another project has the same title"
    )
    size: ProjectSize
    created_at: datetime
    updated_at: datetime
    files: list[File]
    notes: list[Note]
    photos: list[Photo]
    links: list[ProjectLink]
    hardware: list[Hardware]
    complete: Complete
    prints: list[Print] = Field(description="Empty when the journal is switched off")
    planned: list[Planned] = Field(description="What of it is to be printed. As for the prints")
    made: Made | None = Field(
        description="Null when no sliced file says what an object is made of, or without costs"
    )
    members: list[Member]


class TrashItem(BaseModel):
    """Something deleted, that can still come back."""

    id: uuid.UUID
    kind: TrashKind
    title: str = Field(description="Empty for a print without a file: its date names it")
    printed_at: datetime | None = Field(description="For a print")
    project: str | None = Field(description="Title of the project it was in")
    size: int = Field(description="Of its files, in bytes")
    deleted_at: datetime
    deleted_by: str | None = Field(description="Null when the account was deleted")
    erased_at: datetime = Field(description="When it goes for good")


class Restored(BaseModel):
    """Where something went back."""

    project_id: uuid.UUID
