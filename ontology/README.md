# ontology

**Job:** define what the data means in an operator's words: the kinds of
objects, their properties, and how they are linked.

**Belongs here**
- `ontology.yaml`: the definitions, and the only place they are written
- `loader.py`: reads the file and stops with a clear error if it is wrong

**Does not belong here:** SQL, table creation (that is `db/`), or queries (those
are `backend/`).

**Key rules**
- The API accepts only names from `active_objects` and `active_links`.
- Never list `users.password_hash` `attack_labels` or
  `attack_windows`. The last two are the detector's answer key.
- A change to a table needs the same change here.

**Not modelled:** Palantir's ontology also describes actions, such as "approve
alert". Here the backend checks who may do that.
