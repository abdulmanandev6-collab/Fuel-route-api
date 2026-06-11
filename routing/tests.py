from django.test import SimpleTestCase

from routing.services.planner import PlanningError, plan_fuel_stops
from routing.services.stations import RouteStation, Station


def _rs(mile, price, sid="x"):
    st = Station(
        id=sid, name=f"S{sid}", address="addr", city="C", state="ST",
        price=price, lat=0.0, lon=0.0, approx=False,
    )
    return RouteStation(station=st, route_mile=mile, offset_miles=0.5)


class ShortTripTests(SimpleTestCase):
    def test_trip_within_one_tank_uses_single_cheapest_fill(self):
        cands = [_rs(50, 3.50, "a"), _rs(120, 3.00, "b")]
        plan = plan_fuel_stops(cands, 300, vehicle_range=500, mpg=10)
        self.assertEqual(plan.total_gallons, 30.0)
        self.assertEqual(len(plan.stops), 1)
        self.assertEqual(plan.stops[0].station.station.id, "b")
        self.assertAlmostEqual(plan.total_cost, 30.0 * 3.00, places=2)


class LongTripTests(SimpleTestCase):
    def test_pays_for_every_mile_exactly(self):
        prices = [3.0, 3.5, 2.5, 4.0, 2.0, 3.2, 3.8, 2.9, 3.1, 3.6, 2.7]
        cands = [_rs((i + 1) * 100, p, str(i)) for i, p in enumerate(prices)]
        plan = plan_fuel_stops(cands, 1200, vehicle_range=500, mpg=10)
        self.assertAlmostEqual(plan.total_gallons, 120.0, places=3)
        bought = sum(s.gallons for s in plan.stops)
        self.assertAlmostEqual(bought, 120.0, places=2)

    def test_prefers_cheaper_stations(self):
        cands = [_rs(100, 4.0, "hi"), _rs(150, 2.0, "lo"), _rs(550, 3.0, "mid")]
        plan = plan_fuel_stops(cands, 900, vehicle_range=500, mpg=10)
        ids = [s.station.station.id for s in plan.stops]
        self.assertIn("lo", ids)

    def test_infeasible_gap_raises(self):
        cands = [_rs(10, 3.0, "a"), _rs(710, 3.0, "b")]
        with self.assertRaises(PlanningError):
            plan_fuel_stops(cands, 1000, vehicle_range=500, mpg=10)

    def test_no_station_near_origin_raises(self):
        cands = [_rs(600, 3.0, "a")]
        with self.assertRaises(PlanningError):
            plan_fuel_stops(cands, 1000, vehicle_range=500, mpg=10)


class OptimalityTests(SimpleTestCase):
    def test_beats_naive_single_station_fill(self):
        prices = [3.0, 2.0, 5.0, 2.5, 4.0]
        miles = [80, 200, 350, 500, 700]
        cands = [_rs(m, p, str(i)) for i, (m, p) in enumerate(zip(miles, prices))]
        plan = plan_fuel_stops(cands, 800, vehicle_range=500, mpg=10)
        naive = (800 / 10) * 3.0
        self.assertLessEqual(plan.total_cost, naive + 1e-6)
