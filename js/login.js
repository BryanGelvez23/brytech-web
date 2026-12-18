document.querySelector("form").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  try {
    const r = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    if (!r.ok) throw Error((await r.json()).detail);
    location.replace(
      location.search === "?revision=1" ? "/revision/admin" : "/admin",
    );
  } catch (error) {
    form.querySelector("p").textContent = error.message;
  }
};
