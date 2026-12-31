# Stillwater

## Start the app for development

Copy `.env.example` to `.env`, and give each variable a value. Then run this command:

```bash
docker compose up
```

Each service opens only on your machine:

| Service         | Address               |
| --------------- | --------------------- |
| Frontend        | http://localhost:5173 |
| Backend         | http://localhost:8000 |
| Mail catcher    | http://localhost:8025 |
| Postgres        | `localhost:5432`      |
| SMTP (for mail) | `localhost:1025`      |

## The mail catcher

[Mailpit](https://mailpit.axllent.org) accepts each email from the app and shows it on its web page at http://localhost:8025. It sends nothing to the outside, so an email in development cannot go to a real person.

Send the emails to the SMTP port `1025`. From a container, the host is `mailpit`. From your machine, the host is `localhost`. Mailpit accepts each user name and password.

The first sign-in of a person sends a welcome email, so you can see one there. If the app cannot send it, the sign-in still works, and the error is in the log of the backend.

Mailpit keeps the emails in memory. A restart of its container removes them.

## The default categories

At the first sign-in, a person gets a default set of categories. The set is in `backend/src/app/default_categories.yaml`, and the file tells its rules.

Change the file before the first deployment. A change is only for the people who sign in after it. The people from before keep their categories.

The backend reads the file at its start. With a file that breaks a rule, the backend does not start, and the error tells which rule.
