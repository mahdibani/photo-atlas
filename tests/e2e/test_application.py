"""Uses the application like two real users: a browser, the gateway, Keycloak and all the services.

Start the application first, then: pytest tests/e2e
"""

import base64
import json
import os
import re
import secrets
from io import BytesIO

import pytest
from PIL import Image
from playwright.sync_api import Browser, Page, expect, sync_playwright

URL = os.getenv("APP_URL", "http://localhost:8088")
RUN = secrets.token_hex(3)  # new names each time, so the tests can run again
ERIC, ALICE = f"eric-{RUN}", f"alice-{RUN}"


def picture(colour: str) -> dict:
    file = BytesIO()
    Image.new("RGB", (640, 420), colour).save(file, "JPEG")
    return {"name": "photo.jpg", "mimeType": "image/jpeg", "buffer": file.getvalue()}


def new_user(browser: Browser, name: str) -> Page:
    """Create an account in Keycloak, then a gallery."""
    page = browser.new_context(viewport={"width": 1200, "height": 850}).new_page()
    page.problems = []
    page.on("pageerror", lambda error: page.problems.append(str(error)))
    page.on("console", lambda m: page.problems.append(m.text) if "Content Security Policy" in m.text else None)
    page.goto(URL)
    page.get_by_role("button", name="Create an account").click()
    password = secrets.token_urlsafe(12)
    for field, value in {
        "username": name, "password": password, "password-confirm": password,
        "email": f"{name}@example.com", "firstName": "Test", "lastName": "User",
    }.items():
        page.locator(f"#{field}").fill(value)
    page.locator("[type=submit]").click()
    page.get_by_label("Name in the gallery").fill(name)
    page.get_by_label("First name").fill("Test")
    page.get_by_label("Last name").fill("User")
    page.get_by_role("button", name="Create my gallery").click()
    expect(page.get_by_role("heading", name=name)).to_be_visible()
    return page


def add_photo(page: Page, colour: str, title: str, comment: str, place: str) -> None:
    page.locator("input[type=file]").set_input_files(picture(colour))
    page.get_by_label("Title").fill(title)
    page.get_by_label("Comment").fill(comment)
    page.get_by_label("Place").fill(place)
    page.get_by_role("button", name="Add photo").click()
    expect(page.locator("#message")).to_have_text("Your photo was added.")


def photo(page: Page, title: str):
    return page.locator("figure", has=page.get_by_text(title, exact=True))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture(scope="module")
def eric(browser) -> Page:
    page = new_user(browser, ERIC)
    add_photo(page, "royalblue", "Summer swim", "warm water and white sand", "Barcelona, Spain")
    add_photo(page, "gold", "Beach holiday", "swimming in the sea with friends", "Tunis, Tunisia")
    return page


@pytest.fixture(scope="module")
def alice(browser) -> Page:
    return new_user(browser, ALICE)


def test_photos_are_shown_with_their_tags(eric):
    card = photo(eric, "Summer swim")
    expect(card.get_by_text("blue")).to_be_visible()
    expect(card.get_by_text("Barcelona, Spain")).to_be_visible()
    eric.wait_for_function("[...document.images].every((image) => image.naturalWidth > 0)")


def test_edit_a_photo(eric):
    card = photo(eric, "Beach holiday")
    card.get_by_role("button", name="Edit").click()
    title = "<img src=x onerror=alert(1)>"
    form = eric.locator("figure form")
    form.get_by_label("Title").fill(title)
    form.get_by_role("button", name="Save").click()
    expect(photo(eric, title)).to_be_visible()  # shown as text, not run as HTML


def test_places_and_similar_photos(eric):
    eric.get_by_role("link", name="Places").last.click()
    expect(eric.get_by_role("row", name=re.compile("Spain"))).to_contain_text("1")
    eric.get_by_role("button", name="Cities").click()
    expect(eric.get_by_role("row", name=re.compile("Barcelona, Spain"))).to_be_visible()
    eric.get_by_role("link", name="Similar photos").click()
    expect(eric.locator("figure")).to_have_count(2)


def test_still_logged_in_after_a_reload(eric):
    eric.goto(f"{URL}/#/gallery/{ERIC}")
    eric.reload()
    expect(eric.get_by_text("Summer swim")).to_be_visible()


def test_another_user_can_look_but_not_change(eric, alice):
    alice.goto(f"{URL}/#/gallery/{ERIC}")
    expect(alice.get_by_text("Summer swim")).to_be_visible()
    for name in ("Edit", "Delete", "Add photo"):
        expect(alice.get_by_role("button", name=name)).to_have_count(0)

    # The page hides the buttons, but the services must refuse too.
    with alice.expect_request("**/api/photographers/me") as sent:
        alice.reload()
    token = sent.value.all_headers()["authorization"]
    claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
    assert claims["preferred_username"] == ALICE
    with eric.expect_request("**/api/photographers/me") as sent:
        eric.reload()
    eric_claims = sent.value.all_headers()["authorization"].split(".")[1] + "=="
    eric_sub = json.loads(base64.urlsafe_b64decode(eric_claims))["sub"]
    pretend = base64.b64encode(json.dumps({"sub": eric_sub}).encode()).decode()
    for headers in ({}, {"X-Userinfo": pretend}):
        answer = alice.request.delete(
            f"{URL}/api/photo/{ERIC}/1", headers={"Authorization": token, **headers}
        )
        assert answer.status == 403


def test_the_api_needs_a_token(eric):
    pretend = base64.b64encode(b'{"sub": "somebody"}').decode()
    for headers in ({}, {"X-Userinfo": pretend}, {"Authorization": "Bearer invalid"}):
        assert eric.request.get(f"{URL}/api/gallery/{ERIC}", headers=headers).status == 401


def test_keycloak_administration_is_not_public(eric):
    for path in ("/auth/admin/", "/auth/realms/master/"):
        assert eric.request.get(URL + path).status == 404


def test_delete_a_photo_then_log_out(eric):
    eric.goto(f"{URL}/#/gallery/{ERIC}")
    eric.on("dialog", lambda dialog: dialog.accept())
    photo(eric, "Summer swim").get_by_role("button", name="Delete").click()
    expect(eric.locator("figure")).to_have_count(1)
    eric.get_by_role("button", name="Log out").click()
    expect(eric.get_by_role("button", name="Log in")).to_be_visible()


def test_the_page_had_no_errors(eric, alice):
    assert eric.problems == alice.problems == []
