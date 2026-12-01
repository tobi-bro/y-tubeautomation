"""Unit tests for metadata generation."""

import pytest
from app.services.metadata_generator import MetadataGenerator


def test_generate_title():
    gen = MetadataGenerator(default_hashtags="#shorts #gaming")
    title = gen.generate_title("Elden Ring Boss Fight", 1, 5)
    assert "Elden Ring Boss Fight" in title
    assert "Part 1 of 5" in title
    assert "#Shorts" in title


def test_generate_description():
    gen = MetadataGenerator()
    desc = gen.generate_description("Speedrun Highlights", 2, 4, 90, 180)
    assert "Part 2 of 4" in desc
    assert "01:30 – 03:00" in desc
    assert "TOBI SHORTS STUDIO" in desc
    assert "Long Videos. Endless Shorts. Fully Automated." in desc


def test_generate_hashtags():
    gen = MetadataGenerator(default_hashtags="#shorts, #gaming, #gamers")
    tags = gen.generate_hashtags(3, extra=["#viral", "#shorts"])
    tag_list = tags.split()
    assert "#part3" in tag_list
    assert "#shorts" in tag_list
    assert "#gaming" in tag_list
    assert "#viral" in tag_list
    # Ensure no duplicates
    assert len(tag_list) == len(set(tag_list))
