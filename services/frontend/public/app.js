// The pages of the application. The address after # says which one to show:
//   #/                      photographers
//   #/gallery/NAME          photos, or /similar and /places
//   #/places                places of all the photos
import { api, login, logout, register, start } from "./api.js";

const PAGE_SIZE = 12;
const LEVELS = { country: "Countries", city: "Cities", continent: "Continents" };
const view = document.getElementById("view");
const message = document.getElementById("message");

let me = null; // profile of the user
let visit = 0; // changes with each page, to ignore the late answers of the previous one
let images = []; // addresses of the downloaded photos, to free their memory

/** Create an element. Texts are never read as HTML, so a title cannot contain a script. */
function el(tag, properties = {}, ...children) {
  const element = Object.assign(document.createElement(tag), properties);
  element.append(...children.flat().filter((child) => child != null));
  return element;
}

const link = (text, href, active) => {
  const a = el("a", { href }, text);
  if (active) a.setAttribute("aria-current", "page");
  return a;
};
const hint = (text) => el("p", { className: "hint" }, text);
const field = (text, properties) => el("label", {}, text, el("input", properties));
const values = (form) => Object.fromEntries([...new FormData(form)].filter(([, v]) => typeof v === "string"));

function say(text, isError = false) {
  message.textContent = text;
  message.className = isError ? "error" : "";
  message.hidden = !text;
}

/** A button or a form that runs an action, and shows the error if it fails. */
function guard(element, event, action) {
  element.addEventListener(event, async (e) => {
    e.preventDefault();
    const button = event === "submit" ? e.submitter : element;
    button.disabled = true;
    say("");
    try {
      await action();
    } catch (error) {
      say(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
  return element;
}
const button = (text, action, className = "") =>
  guard(el("button", { type: "button", className }, text), "click", action);

/** A list with a button "Show more". */
async function pages(load, item, empty, className = "grid") {
  const list = el("div", { className });
  let offset = 0;
  const more = button("Show more", next);
  async function next() {
    const result = await load(offset, PAGE_SIZE);
    offset += result.items.length;
    list.append(...result.items.map(item));
    more.hidden = !result.has_more;
  }
  await next();
  return offset ? [list, more] : [hint(empty)];
}

function welcome() {
  return el("section", { className: "hero" },
    el("h1", {}, "Your photos, place by place"),
    hint("Share your photos, see where they were taken, and group the ones that tell a similar story."),
    el("p", {}, button("Log in", login, "main"), " ", button("Create an account", register)));
}

function newProfile() {
  const form = el("form", {},
    field("Name in the gallery", { name: "display_name", required: true, maxLength: 16, pattern: "[A-Za-z0-9_\\-]+", title: "Letters, numbers, - and _" }),
    field("First name", { name: "first_name", required: true, maxLength: 32 }),
    field("Last name", { name: "last_name", required: true, maxLength: 32 }),
    field("Interests, separated by commas", { name: "interests" }),
    el("button", { className: "main" }, "Create my gallery"));
  guard(form, "submit", async () => {
    const profile = values(form);
    profile.interests = profile.interests.split(",").map((i) => i.trim()).filter(Boolean);
    await api.createProfile(profile);
    me = await api.me();
    location.hash = `#/gallery/${me.display_name}`;
  });
  return [el("h1", {}, "Create your gallery"), hint("Other photographers will see this profile."), el("div", { className: "card" }, form)];
}

async function photographers() {
  return [
    el("div", { className: "bar" }, el("h1", {}, "Photographers")),
    await pages(api.photographers,
      (p) => el("a", { className: "person", href: `#/gallery/${p.display_name}` }, p.display_name),
      "No photographer yet."),
  ];
}

const descriptionFields = (photo = {}) => [
  field("Title", { name: "title", maxLength: 100, value: photo.title ?? "" }),
  field("Comment", { name: "comment", maxLength: 200, value: photo.comment ?? "" }),
  field("Place", { name: "location", maxLength: 100, placeholder: "Paris, France", value: photo.location ?? "" }),
];

function uploadForm(name) {
  const file = el("input", { type: "file", accept: "image/jpeg,image/png", required: true });
  const form = el("form", {},
    el("label", {}, "JPEG or PNG, 10 MB at most", file), descriptionFields(),
    el("button", { className: "main" }, "Add photo"));
  guard(form, "submit", async () => {
    const { photo_id } = await api.upload(name, file.files[0]);
    await api.describe(name, photo_id, values(form));
    await show();
    say("Your photo was added.");
  });
  return el("section", { className: "card" }, el("h2", {}, "Add a photo"), form);
}

function photoCard(name, id) {
  const current = visit;
  const picture = el("img", { alt: "" });
  const caption = el("figcaption", {}, hint("Loading…"));
  const card = el("figure", { className: "photo" }, el("div", { className: "frame" }, picture), caption);

  function read(photo) {
    picture.alt = photo.title || `Photo ${id}`;
    const actions = el("div", { className: "actions" },
      button("Edit", () => edit(photo)),
      button("Delete", async () => {
        if (!confirm("Delete this photo?")) return;
        await api.remove(name, id);
        card.remove();
      }, "danger"));
    caption.replaceChildren(
      el("strong", {}, photo.title || "Untitled"),
      ...[photo.comment, photo.location && `📍 ${photo.location}`].filter(Boolean).map((t) => el("p", {}, t)),
      el("div", { className: "tags" }, photo.tags.map((tag) => el("span", {}, tag))),
      ...(me?.display_name === name ? [actions] : []));
  }

  function edit(photo) {
    const form = el("form", {}, descriptionFields(photo),
      el("div", { className: "actions" },
        el("button", { className: "main" }, "Save"), button("Cancel", () => read(photo))));
    guard(form, "submit", async () => {
      await api.describe(name, id, values(form));
      read(await api.attributes(name, id));
    });
    caption.replaceChildren(form);
  }

  api.attributes(name, id).then(read, (error) => caption.replaceChildren(hint(error.message)));
  api.image(name, id).then((blob) => {
    if (current !== visit) return;
    picture.src = URL.createObjectURL(blob);
    images.push(picture.src);
  }, () => { picture.alt = "This photo cannot be loaded"; });
  return card;
}

async function similarPhotos(name) {
  const result = await api.similar(name);
  if (!result.groups.length) return hint("Add titles and comments to your photos to group them.");
  return result.groups.map((group) => el("section", {},
    el("h2", {}, `${group.label} (${group.photo_count})`),
    el("div", { className: "grid" }, group.photos.map((p) => photoCard(name, p.photo_id)))));
}

/** Photos per place: a bar and a number for each one. Without a name: all photographers. */
async function places(name) {
  const result = el("div");
  const tabs = el("div", { className: "tabs" });
  async function choose(level) {
    const stats = await api.places(name, level);
    tabs.replaceChildren(...Object.entries(LEVELS).map(([key, text]) => {
      const tab = button(text, () => choose(key));
      if (key === level) tab.setAttribute("aria-current", "true");
      return tab;
    }));
    const most = Math.max(...stats.groups.map((g) => g.photo_count));
    const rows = stats.groups.map((g) => {
      const bar = el("progress", { max: most, value: g.photo_count });
      bar.setAttribute("aria-hidden", "true"); // the number says the same
      return el("tr", {},
        el("th", { scope: "row" }, g.country ? `${g.name}, ${g.country}` : g.name),
        el("td", {}, bar), el("td", { className: "number" }, String(g.photo_count)));
    });
    const unknown = stats.unclassified_photos;
    result.replaceChildren(
      rows.length
        ? el("table", {},
            el("thead", {}, el("tr", {}, el("th", {}, "Place"), el("th"), el("th", {}, "Photos"))),
            el("tbody", {}, rows))
        : hint("No photo with a known place yet."),
      ...(unknown ? [hint(`${unknown} photo${unknown > 1 ? "s" : ""} without a known place.`)] : []));
  }
  await choose("country");
  return el("section", { className: "card" }, el("div", { className: "bar" }, tabs), result);
}

async function gallery(name, tab = "") {
  const base = `#/gallery/${name}`;
  const tabs = el("div", { className: "tabs" },
    link("Photos", base, !tab),
    link("Similar photos", `${base}/similar`, tab === "similar"),
    link("Places", `${base}/places`, tab === "places"));
  const content =
    tab === "similar" ? await similarPhotos(name)
    : tab === "places" ? await places(name)
    : await pages((offset, limit) => api.photos(name, offset, limit), (p) => photoCard(name, p.photo_id), "No photo yet.");
  return [
    el("div", { className: "bar" }, el("h1", {}, name), tabs),
    !tab && me?.display_name === name ? uploadForm(name) : null,
    content,
  ];
}

function route() {
  const [first, name, tab] = location.hash.replace(/^#\//, "").split("/").map(decodeURIComponent);
  if (first === "gallery" && name) return gallery(name, tab);
  if (first === "places") return places().then((card) => [el("div", { className: "bar" }, el("h1", {}, "Places")), card]);
  if (first === "new") return newProfile();
  return photographers();
}

function menu() {
  const mine = me ? `#/gallery/${me.display_name}` : "#/new";
  const here = location.hash || "#/";
  document.getElementById("nav").replaceChildren(
    link("Photographers", "#/", here === "#/"),
    link(me ? "My gallery" : "Create my gallery", mine, here.startsWith(mine)),
    link("Places", "#/places", here === "#/places"));
}

async function show() {
  const current = ++visit;
  say("");
  menu();
  let content;
  try {
    content = await route();
  } catch (error) {
    content = [];
    if (current === visit) say(error.message, true);
  }
  if (current !== visit) return;
  images.splice(0).forEach((address) => URL.revokeObjectURL(address));
  view.replaceChildren(...[content].flat(2).filter(Boolean));
}

try {
  if (await start()) {
    document.getElementById("account").append(button("Log out", logout));
    me = await api.me();
    if (!me && !location.hash) location.hash = "#/new";
    window.addEventListener("hashchange", show);
    await show();
  } else {
    view.replaceChildren(welcome());
  }
} catch (error) {
  view.replaceChildren();
  say(`The application is not available. ${error?.message ?? ""}`, true);
}
