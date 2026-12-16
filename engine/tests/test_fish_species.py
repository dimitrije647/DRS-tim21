"""Public fish species listing."""

from app.models.location import FishSpecies


def test_list_fish_species_without_authentication(client, fish_species):
    response = client.get("/api/fish-species")

    assert response.status_code == 200
    assert response.get_json() == {
        "data": [
            {
                "id": fish_species.id,
                "name": fish_species.name,
                "scientific_name": fish_species.scientific_name,
            }
        ]
    }


def test_list_all_fish_species_sorted_by_name(client, database, fish_species):
    database.session.add_all([FishSpecies(name="Zander"), FishSpecies(name="Carp")])
    database.session.commit()

    response = client.get("/api/fish-species")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert [item["name"] for item in data] == ["Carp", fish_species.name, "Zander"]
    assert data[0]["scientific_name"] is None


def test_list_fish_species_empty(client, database):
    response = client.get("/api/fish-species")

    assert response.status_code == 200
    assert response.get_json() == {"data": []}
