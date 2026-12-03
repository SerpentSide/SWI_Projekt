"""Read-only check of the committed state in the test DB (separate connection, not through the app)."""
import sqlite3, sys
c = sqlite3.connect("file:/home/user/c10/run/cinema.sqlite3?mode=ro", uri=True)
print("reservations total:", c.execute("select count(*) from reservations").fetchone()[0])
for rid in sys.argv[1:]:
    print("reservation", rid, c.execute("select id,user_id,screening_id,state,confirmed_at from reservations where id=?", (rid,)).fetchone(),
          c.execute("select seat_id,state from reservation_seats where reservation_id=? order by seat_id", (rid,)).fetchall())
print("seats 11-13 of screening 4:", c.execute("select reservation_id,seat_id,state from reservation_seats where screening_id=4 and seat_id in (11,12,13) order by seat_id").fetchall())
print("double-CONFIRMED seats:", c.execute("select screening_id,seat_id,count(*) from reservation_seats where state='CONFIRMED' group by 1,2 having count(*)>1").fetchall())
