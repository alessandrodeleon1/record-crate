# RecordCrate

RecordCrate is a web app for buying and selling physical records. Users catalog the
copies they own, list them for sale, add other people's listings to a cart, check out,
and track orders through to delivery.

Built with Django 6.1 and MySQL (SQLite works for local development and tests).

## Run
```bash
nohup python manage.py runserver 0.0.0.0:8000
# store logs
nohup python manage.py runserver 0.0.0.0:8000 > server.log 2>&1 &
# make available on the internet
sudo tailscale funnel --bg 8000
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Option A: SQLite (no database server needed)
export DJANGO_DB=sqlite
# Option B: MySQL (default). Create the database first, then set DB_* if needed:
#   DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT

python manage.py migrate
python manage.py seed_demo          # demo users and listings (safe to re-run)
python manage.py runserver
```

Demo logins created by `seed_demo` (password `demo-pass-123`):

| Username         | Role                                     |
|------------------|------------------------------------------|
| `seller_demo`    | Has listings for sale                    |
| `buyer_demo`     | Use this one to try the cart and checkout|
| `collector_demo` | Owns one copy, not for sale              |

## Configuration

Settings are read from environment variables. Defaults match the original dev setup.

| Variable                  | Purpose                                             |
|---------------------------|-----------------------------------------------------|
| `DJANGO_SECRET_KEY`       | **Required in production.** Don't reuse the dev key.|
| `DJANGO_DEBUG`            | `0` in production (default `1`).                    |
| `DJANGO_ALLOWED_HOSTS`    | Comma-separated hostnames.                          |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins, e.g. `https://myapp.example.com` |
| `DJANGO_DB`               | `mysql` (default) or `sqlite`.                      |
| `DB_NAME` `DB_USER` `DB_PASSWORD` `DB_HOST` `DB_PORT` | MySQL connection.       |

## Running the tests

```bash
DJANGO_DB=sqlite python manage.py test recordcrate
```

The suite has 57 tests. The rubric-mapped system tests are in `recordcrate/tests/test_system_tasks.py`.

## Deployment

1. Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS`, and `DJANGO_CSRF_TRUSTED_ORIGINS`, plus the `DB_*` variables.
2. `python manage.py migrate` and `python manage.py seed_demo`.
3. `python manage.py collectstatic`, then serve with a WSGI server such as gunicorn: `gunicorn mysite.wsgi`.
4. Put it behind HTTPS (or use Tailscale Funnel, as the original project does).

**Existing database:** the tables already exist, so run `python manage.py migrate --fake-initial`
instead of `migrate`. This marks the initial migration as applied without recreating the tables.

## Project layout

```
mysite/                  project settings and root URLconf
recordcrate/
  models.py              Release, Item, Owns, Orders, Order_Item
  services.py            cart, checkout, and order-status business logic
  views.py               HTTP layer; thin, delegates to services
  forms.py               ModelForms and validation
  urls.py                URL routes
  admin.py               Django admin configuration
  management/commands/   seed_demo
  templates/             HTML templates
  static/css/            stylesheet
  tests/                 test suite
```

## Data model

| Table        | Meaning |
|--------------|---------|
| `Release`    | A title in the catalog (artist, year, label, genre). |
| `Item`       | One physical copy of a release, with format, condition, price, and `for_sale`. |
| `Owns`       | Who owns each copy. Every item has exactly one owner. |
| `Orders`     | An order between one buyer and one seller. `shipping_status` is `cart`, `pending`, `shipped`, or `arrived`. |
| `Order_Item` | A copy inside an order or cart. Unique per (order, item). |

A buyer has one open cart per seller, so each seller ships their own orders.

## Cart and order lifecycle

```
add to cart ──► cart ──checkout──► pending ──seller ships──► shipped ──buyer confirms──► arrived
                 │
                 └── if an item is sold or unlisted first, it is removed from the cart
```

On checkout, in one transaction:
- the item rows are locked, so two buyers can't buy the same copy at the same time,
- the copy's ownership moves from seller to buyer,
- the copy is marked not for sale and removed from other people's carts,
- carts left empty are deleted.

## Usability notes

- Every action shows a confirmation or error message.
- Listings show the state of each card for the current user: "Add to cart", "In your cart", or "Unlist".
- Sellers see a "Mark as shipped" button on pending orders. Buyers see "I received this order" on shipped ones.
- Privacy: order history and order pages are only visible to the people involved. Open carts are visible only to their buyer.

## Testing summary

| Area | File | What it covers |
|------|------|----------------|
| System tasks | `test_system_tasks.py` | 3 retrieval tasks (search, genre filter, order totals), plus insert, delete, and update tasks |
| Cart | `test_cart.py` | Adding and removing, per-seller carts, self-purchase and unlisted-item rejection |
| Checkout | `test_checkout.py` | Ownership transfer, sold-out items, empty carts, validation, double-purchase prevention |
| Orders | `test_orders.py` | Status flow and permissions, privacy of order pages and lists |
| Pages | `test_pages.py` | Every page renders for anonymous and logged-in users |

## Contributors

<!-- Group members and their contributions go here (rubric A.8). -->

- _Name_: _what they worked on_

## References

- Django Software Foundation. *Django documentation*, version 6.1. https://docs.djangoproject.com/en/6.1/
- Django Software Foundation. *Testing in Django*. https://docs.djangoproject.com/en/6.1/topics/testing/
- Django Software Foundation. *Database transactions and `select_for_update`*. https://docs.djangoproject.com/en/6.1/ref/models/querysets/#select-for-update
