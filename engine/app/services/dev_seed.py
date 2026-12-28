"""Development seed data (DEVELOPMENT ONLY — run via `flask seed-dev`).

Idempotent and non-destructive: records are matched by natural keys (user email,
species name, location author + name). Missing records are created; existing
records — including any changes you made to them — are left untouched. Nothing
is ever deleted.

All accounts share DEV_PASSWORD. These are fictional, local-only credentials.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.extensions import db
from app.models.enums import Difficulty, Gender, Season, TimeOfDay, UserRole, WaterType
from app.models.location import FishingLocation, FishSpecies
from app.models.user import User
from app.services import ranking_cache

DEV_PASSWORD = "DevPassword123!"

DEV_USERS = [
    # email, first name, last name, role, gender, date of birth, street, number
    ("admin@example.com", "Ana", "Petrović", UserRole.ADMIN, Gender.FEMALE, date(1985, 3, 12), "Knez Mihailova", "10"),
    ("marko.author@example.com", "Marko", "Jovanović", UserRole.AUTHOR, Gender.MALE, date(1979, 7, 4), "Bulevar oslobođenja", "45"),
    ("jelena.author@example.com", "Jelena", "Nikolić", UserRole.AUTHOR, Gender.FEMALE, date(1990, 11, 23), "Zmaj Jovina", "7"),
    ("stefan.angler@example.com", "Stefan", "Ilić", UserRole.ANGLER, Gender.MALE, date(1996, 1, 30), "Cara Dušana", "112"),
    ("milica.angler@example.com", "Milica", "Đorđević", UserRole.ANGLER, Gender.FEMALE, date(2000, 5, 17), "Vojvode Mišića", "3"),
    ("nikola.angler@example.com", "Nikola", "Stojanović", UserRole.ANGLER, Gender.OTHER, date(1988, 9, 9), "Njegoševa", "21"),
]

DEV_FISH_SPECIES = [
    ("Common carp", "Cyprinus carpio"),
    ("Northern pike", "Esox lucius"),
    ("Zander", "Sander lucioperca"),
    ("Wels catfish", "Silurus glanis"),
    ("Brown trout", "Salmo trutta"),
    ("Huchen", "Hucho hucho"),
    ("European chub", "Squalius cephalus"),
    ("European perch", "Perca fluviatilis"),
    ("Grayling", "Thymallus thymallus"),
]

DEV_LOCATIONS = [
    {
        "author": "marko.author@example.com",
        "name": "Srebrno jezero — north shore",
        "description": "Calm lake water with easy access from the promenade.",
        "latitude": "44.771200", "longitude": "21.408900",
        "water_type": WaterType.LAKE, "difficulty": Difficulty.EASY,
        "recommended_season": Season.SUMMER, "recommended_time_of_day": TimeOfDay.EVENING,
        "recommended_duration_hours": "4.0", "recommended_anglers": 2,
        "equipment_and_bait": "Feeder rod, boilies, sweet corn",
        "fishing_technique": "Feeder fishing",
        "species": ["Common carp", "European perch"], "tags": ["family friendly", "parking"],
    },
    {
        "author": "marko.author@example.com",
        "name": "Dunav — Zemun quay",
        "description": "Strong current along the quay; deeper water near the bridge pillars.",
        "latitude": "44.845200", "longitude": "20.412000",
        "water_type": WaterType.RIVER, "difficulty": Difficulty.MEDIUM,
        "recommended_season": Season.AUTUMN, "recommended_time_of_day": TimeOfDay.NIGHT,
        "recommended_duration_hours": "6.0", "recommended_anglers": 2,
        "equipment_and_bait": "Heavy spinning rod, wobblers, live bait",
        "fishing_technique": "Spinning and bottom fishing",
        "species": ["Zander", "Wels catfish"], "tags": ["city", "night fishing"],
    },
    {
        "author": "marko.author@example.com",
        "name": "Ribnjak Ečka",
        "description": "Managed fish ponds near Zrenjanin.",
        "latitude": "45.317000", "longitude": "20.451000",
        "water_type": WaterType.POND, "difficulty": Difficulty.EASY,
        "recommended_season": Season.SPRING, "recommended_time_of_day": TimeOfDay.MORNING,
        "recommended_duration_hours": "5.0", "recommended_anglers": 4,
        "equipment_and_bait": "Float rod, worms, bread",
        "fishing_technique": "Float fishing",
        "species": ["Common carp"], "tags": ["beginner"],
    },
    {
        "author": "jelena.author@example.com",
        "name": "Zlatarsko jezero — dam side",
        "description": "Mountain reservoir; steep banks near the dam.",
        "latitude": "43.557800", "longitude": "19.826900",
        "water_type": WaterType.RESERVOIR, "difficulty": Difficulty.MEDIUM,
        "recommended_season": Season.SPRING, "recommended_time_of_day": TimeOfDay.DAWN,
        "recommended_duration_hours": "8.0", "recommended_anglers": 3,
        "equipment_and_bait": "Spinning rod, spoons, soft plastics",
        "fishing_technique": "Spinning",
        "species": ["Northern pike", "European perch", "Common carp"], "tags": ["mountain"],
    },
    {
        "author": "jelena.author@example.com",
        "name": "Uvac canyon meanders",
        "description": "Remote canyon reservoir, reachable by boat only.",
        "latitude": "43.418000", "longitude": "19.975000",
        "water_type": WaterType.RESERVOIR, "difficulty": Difficulty.HARD,
        "recommended_season": Season.SUMMER, "recommended_time_of_day": TimeOfDay.MORNING,
        "recommended_duration_hours": "10.0", "recommended_anglers": 2,
        "equipment_and_bait": "Light spinning rod, small spinners",
        "fishing_technique": "Boat spinning",
        "species": ["European chub", "Brown trout"], "tags": ["boat required", "nature reserve"],
    },
    {
        "author": "jelena.author@example.com",
        "name": "Drina — Bajina Bašta rapids",
        "description": "Cold, fast mountain river. Catch and release for huchen.",
        "latitude": "43.971400", "longitude": "19.566700",
        "water_type": WaterType.RIVER, "difficulty": Difficulty.HARD,
        "recommended_season": Season.WINTER, "recommended_time_of_day": TimeOfDay.AFTERNOON,
        "recommended_duration_hours": "6.0", "recommended_anglers": 1,
        "equipment_and_bait": "Fly rod, nymphs, streamers",
        "fishing_technique": "Fly fishing",
        "species": ["Huchen", "Grayling", "Brown trout"], "tags": ["catch and release", "fly fishing"],
    },
    {
        "author": "admin@example.com",
        "name": "Palićko jezero — east bank",
        "description": "Shallow lake near Subotica with well-kept banks.",
        "latitude": "46.097300", "longitude": "19.765800",
        "water_type": WaterType.LAKE, "difficulty": Difficulty.EASY,
        "recommended_season": Season.ALL_YEAR, "recommended_time_of_day": TimeOfDay.ANY_TIME,
        "recommended_duration_hours": "3.0", "recommended_anglers": 3,
        "equipment_and_bait": "Float rod, maggots",
        "fishing_technique": "Float fishing",
        "species": ["Common carp", "European perch"], "tags": ["accessible"],
    },
]


@dataclass
class SeedResult:
    created: dict[str, int] = field(default_factory=lambda: {"users": 0, "fish_species": 0, "locations": 0})
    existing: dict[str, int] = field(default_factory=lambda: {"users": 0, "fish_species": 0, "locations": 0})
    users: list[User] = field(default_factory=list)
    locations: list[FishingLocation] = field(default_factory=list)


def seed_development_data() -> SeedResult:
    result = SeedResult()

    users_by_email: dict[str, User] = {}
    for email, first, last, role, gender, born, street, number in DEV_USERS:
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email, first_name=first, last_name=last, role=role, gender=gender,
                date_of_birth=born, country="Serbia", street=street, street_number=number,
            )
            user.set_password(DEV_PASSWORD)
            db.session.add(user)
            result.created["users"] += 1
        else:
            result.existing["users"] += 1
        users_by_email[email] = user
        result.users.append(user)

    species_by_name: dict[str, FishSpecies] = {}
    for name, scientific_name in DEV_FISH_SPECIES:
        species = db.session.scalar(select(FishSpecies).where(FishSpecies.name == name))
        if species is None:
            species = FishSpecies(name=name, scientific_name=scientific_name)
            db.session.add(species)
            result.created["fish_species"] += 1
        else:
            result.existing["fish_species"] += 1
        species_by_name[name] = species

    db.session.flush()  # assign ids before linking locations

    for spec in DEV_LOCATIONS:
        author = users_by_email[spec["author"]]
        location = db.session.scalar(
            select(FishingLocation).where(
                FishingLocation.author_id == author.id, FishingLocation.name == spec["name"]
            )
        )
        if location is None:
            location = FishingLocation(
                author=author,
                name=spec["name"],
                description=spec["description"],
                latitude=Decimal(spec["latitude"]),
                longitude=Decimal(spec["longitude"]),
                water_type=spec["water_type"],
                difficulty=spec["difficulty"],
                recommended_season=spec["recommended_season"],
                recommended_time_of_day=spec["recommended_time_of_day"],
                recommended_duration_hours=Decimal(spec["recommended_duration_hours"]),
                recommended_anglers=spec["recommended_anglers"],
                equipment_and_bait=spec["equipment_and_bait"],
                fishing_technique=spec["fishing_technique"],
                tags=spec["tags"],
                fish_species=[species_by_name[name] for name in spec["species"]],
            )
            db.session.add(location)
            result.created["locations"] += 1
        else:
            result.existing["locations"] += 1
        result.locations.append(location)

    db.session.commit()
    ranking_cache.invalidate_both_rankings()
    return result
