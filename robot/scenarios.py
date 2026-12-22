"""Read the same scenario definitions in the CLI and the notebook."""
import gzip
import json


def read_input(path):
    """Read a standalone JSON world or a compressed suite layout."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    if "profiles" in data:
        profiles = data["profiles"]
        if not isinstance(profiles, dict) or not profiles or not isinstance(data.get("world"), dict):
            raise ValueError("Expected a suite file with a world and named profiles")
    return data


def select_world(data, profile=None):
    """Combine the shared layout with the chosen trajectory revisions."""
    if "profiles" not in data:
        if profile is not None:
            raise ValueError("--profile and --list-profiles require a suite file")
        return data

    profiles = data["profiles"]
    if profile not in profiles:
        reason = "Specify --profile" if profile is None else f"Unknown profile {profile!r}"
        raise ValueError(f"{reason}. Available profiles: {', '.join(sorted(profiles))}")
    return dict(data["world"], revisions=profiles[profile])
