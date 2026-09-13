import argparse
import datetime

from patrice_monitor import config, db, digest, ntfy

URGENT_CATEGORIES = {"scam_phishing", "unusual_purchase"}

# Senders that should always trigger an immediate ntfy push, regardless of
# classification category. Thumbtack: Mike has an open account-deletion
# request for Patrice and wants to see any reply right away rather than
# waiting for the next daily digest.
URGENT_SENDER_DOMAINS = {"thumbtack.com"}

# For a push that depends on an email's *content* rather than category or
# sender (e.g. a Walmart prescription-denial notice, which is otherwise
# ordinary important_mail from a routine sender), the agent instructions
# pass `flag --force-push` instead of adding to the set above.


def _parse_bool(value: str) -> bool:
    if value.lower() in ("1", "true", "yes"):
        return True
    if value.lower() in ("0", "false", "no"):
        return False
    raise argparse.ArgumentTypeError(f"expected a boolean, got {value!r}")


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _connect():
    return db.init_db(config.get_db_path())


def cmd_is_processed(args):
    conn = _connect()
    print("true" if db.is_processed(conn, args.email_id) else "false")


def cmd_mark_processed(args):
    conn = _connect()
    db.mark_processed(conn, args.email_id, _now())


def cmd_flag(args):
    conn = _connect()
    db.add_flagged_item(
        conn,
        email_id=args.email_id,
        timestamp=_now(),
        category=args.category,
        sender=args.sender,
        subject=args.subject,
        excerpt=args.excerpt,
        reasoning=args.reasoning,
    )
    sender_domain = args.sender.rsplit("@", 1)[-1].lower()
    if (
        args.category in URGENT_CATEGORIES
        or sender_domain in URGENT_SENDER_DOMAINS
        or args.force_push
    ):
        label = args.category.replace("_", " ")
        ntfy.send_notification(
            title=f"Patrice: {label}",
            message=f"{args.subject} (from {args.sender}). {args.reasoning}",
            priority="high",
            conn=conn,
        )


def cmd_merchant_seen(args):
    conn = _connect()
    print("true" if db.merchant_seen_before(conn, args.sender) else "false")


def cmd_track_invite(args):
    conn = _connect()
    if args.rsvp_status == "needs-action":
        db.upsert_invite(
            conn,
            event_id=args.event_id,
            summary=args.summary,
            sender=args.sender,
            start_time=args.start_time,
            first_seen_at=_now(),
        )
    else:
        db.clear_invite_tracking(conn, args.event_id)


def cmd_check_invites(args):
    conn = _connect()
    cutoff_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        hours=args.cutoff_hours
    )
    cutoff = cutoff_dt.isoformat()
    stale = db.get_unflagged_stale_invites(conn, cutoff)
    for invite in stale:
        ntfy.send_notification(
            title="Patrice: invite unanswered",
            message=(
                f"{invite['summary']} from {invite['sender']} "
                f"(starts {invite['start_time']}) has no RSVP yet."
            ),
            priority="high",
            conn=conn,
        )
        db.mark_invite_flagged(conn, invite["event_id"], _now())


def cmd_send_digest(args):
    conn = _connect()
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).isoformat()
    important_rows = db.get_undelivered_important_mail(conn)
    urgent_rows = db.get_urgent_items_since(conn, since)
    important_items = [dict(row) for row in important_rows]
    urgent_recap = [dict(row) for row in urgent_rows]
    inline, full = digest.format_digest(
        important_items, urgent_recap, config.get_fastmail_account_params()
    )
    ntfy.send_notification(
        title="Patrice: daily digest",
        message=inline,
        attach_filename="patrice-digest.txt",
        attach_content=full,
        conn=conn,
    )
    if important_rows:
        db.mark_digest_delivered(conn, [row["id"] for row in important_rows], _now())


def cmd_record_run(args):
    conn = _connect()
    db.record_run(conn, args.job, _now(), args.status, args.error)


def cmd_record_run_metrics(args):
    conn = _connect()
    since = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=15)
    ).isoformat()
    db.record_run_metrics(
        conn,
        args.job,
        since=since,
        cost_usd=args.cost_usd,
        duration_ms=args.duration_ms,
        num_turns=args.num_turns,
        permission_denials=args.permission_denials,
        is_error=args.is_error,
        stop_reason=args.stop_reason,
        result_summary=args.result_summary,
    )


def cmd_check_failures(args):
    conn = _connect()
    count = db.consecutive_failures(conn, args.job)
    if count >= args.threshold:
        ntfy.send_notification(
            title="Patrice monitoring is broken",
            message=f"The '{args.job}' job has failed {count} times in a row. Check it.",
            priority="high",
            conn=conn,
        )
        print(f"alerted: {count} consecutive failures")
    else:
        print(f"not alerting: {count} consecutive failures (threshold {args.threshold})")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="patrice_monitor")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("is-processed")
    p.add_argument("--email-id", required=True)
    p.set_defaults(func=cmd_is_processed)

    p = sub.add_parser("mark-processed")
    p.add_argument("--email-id", required=True)
    p.set_defaults(func=cmd_mark_processed)

    p = sub.add_parser("flag")
    p.add_argument("--email-id", required=True)
    p.add_argument("--category", required=True,
                    choices=["scam_phishing", "unusual_purchase", "important_mail"])
    p.add_argument("--sender", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--excerpt", required=True)
    p.add_argument("--reasoning", required=True)
    p.add_argument(
        "--force-push", action="store_true",
        help=(
            "Send the immediate ntfy push even though the category alone "
            "wouldn't trigger one (e.g. an important_mail item the agent "
            "judges needs to reach Mike right away, like a prescription "
            "denial). The item is still recorded and shows up in the next "
            "digest as usual."
        ),
    )
    p.set_defaults(func=cmd_flag)

    p = sub.add_parser("merchant-seen")
    p.add_argument("--sender", required=True)
    p.set_defaults(func=cmd_merchant_seen)

    p = sub.add_parser("track-invite")
    p.add_argument("--event-id", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--sender", required=True)
    p.add_argument("--start-time", required=True)
    p.add_argument("--rsvp-status", default="needs-action")
    p.set_defaults(func=cmd_track_invite)

    p = sub.add_parser("check-invites")
    p.add_argument("--cutoff-hours", type=float, default=48)
    p.set_defaults(func=cmd_check_invites)

    p = sub.add_parser("send-digest")
    p.set_defaults(func=cmd_send_digest)

    p = sub.add_parser("record-run")
    p.add_argument("--job", required=True)
    p.add_argument("--status", required=True, choices=["success", "failure"])
    p.add_argument("--error", default=None)
    p.set_defaults(func=cmd_record_run)

    p = sub.add_parser("record-run-metrics")
    p.add_argument("--job", required=True)
    p.add_argument("--cost-usd", type=float, default=None)
    p.add_argument("--duration-ms", type=int, default=None)
    p.add_argument("--num-turns", type=int, default=None)
    p.add_argument("--permission-denials", type=int, default=None)
    p.add_argument("--is-error", type=_parse_bool, default=None)
    p.add_argument("--stop-reason", default=None)
    p.add_argument("--result-summary", default=None)
    p.set_defaults(func=cmd_record_run_metrics)

    p = sub.add_parser("check-failures")
    p.add_argument("--job", required=True)
    p.add_argument("--threshold", type=int, default=3)
    p.set_defaults(func=cmd_check_failures)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
