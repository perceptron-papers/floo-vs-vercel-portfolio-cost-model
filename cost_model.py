#!/usr/bin/env python3
"""Total-cost model: 10 internal tools, 5 people pushing code, one month.

Vercel figures are listed prices from vercel.com/pricing, read Dec 16, 2026.
Floo figures are listed prices from getfloo.com/pricing, read Dec 16, 2026
(rates effective Dec 15, 2026). Nothing here is a measured competitor bill.
No competitor account was used.

Run: python3 cost_model.py
     python3 cost_model.py --builders 1
     python3 cost_model.py --tools 10 --builders 5 --invocations-per-tool 100000
"""
import argparse

# ---- Listed prices, Vercel Pro (vercel.com/pricing, Dec 16, 2026) ----
VERCEL = {
    "seat_per_month": 20.00,        # Developer seat; platform fee includes 1
    "usage_credit": 20.00,          # per team, expires monthly, no rollover
    "invocation_per_million": 0.60,
    "active_cpu_per_hour": 0.128,   # Fluid, starting rate (iad1)
    "memory_per_gb_hour": 0.0106,   # Fluid provisioned memory, starting rate
    "function_memory_gb": 2.0,      # documented default function size
    "build_per_cpu_minute": 0.0035, # Elastic; Standard is $0.014/min at 4 vCPU
    # Flat Rate CDN base tier is included: 1M CDN requests, 1 TB transfer.
    # This portfolio stays inside it, so CDN lines are $0.
    # Postgres is not a Vercel line: Vercel Postgres was discontinued and
    # databases come from Marketplace providers on a separate bill.
    # Excluding it favors Vercel in this model.
}

# ---- Listed prices, Floo Pro (getfloo.com/pricing, Dec 16, 2026) ----
FLOO = {
    "pro_plan_per_month": 25.00,    # up to 5 builders, unlimited apps
    "pro_included_credits": 25.0,   # monthly credits match the plan price
    "team_plan_per_month": 250.00,  # up to 50 builders, 250 credits
    "team_included_credits": 250.0,
    "extra_credit_price": 1.00,     # extra credits are $1 each
    "cpu_serving_per_vcpu_hour": 0.144288,
    "memory_per_gib_hour": 0.01503,
    "service_memory_gib": 0.5,      # default-size service on the pricing page
    "build_per_vcpu_minute": 0.0035,
    "postgres_min_per_db_month": 3.0,  # dev and prod together, usage counts
    "http_per_million": 0.668,
    "cdn_egress_per_gib": 0.1336,
}


def portfolio(tools, invocations_per_tool, builds_per_tool):
    """One workload definition, applied identically to both platforms."""
    return {
        "tools": tools,
        "invocations": tools * invocations_per_tool,   # page loads + API routes
        "active_cpu_seconds_each": 0.100,             # code on CPU per request
        "busy_seconds_each": 0.300,                   # instance busy, incl. I/O wait
        "builds": tools * builds_per_tool,            # production + previews
        "build_minutes_each": 3,
        "build_vcpus": 4,                             # Standard-class machine
        "cdn_egress_gib": 20,                         # internal traffic, modest
    }


def vercel(w, builders):
    inv = w["invocations"]
    lines = {
        "seats": builders * VERCEL["seat_per_month"],
        "invocations": inv / 1e6 * VERCEL["invocation_per_million"],
        "active_cpu": inv * w["active_cpu_seconds_each"] / 3600
                      * VERCEL["active_cpu_per_hour"],
        "provisioned_memory": inv * w["busy_seconds_each"] / 3600
                      * VERCEL["function_memory_gb"]
                      * VERCEL["memory_per_gb_hour"],
        "builds": w["builds"] * w["build_minutes_each"] * w["build_vcpus"]
                  * VERCEL["build_per_cpu_minute"],
        "cdn": 0.0,  # inside the included Flat Rate CDN base tier
        "postgres": 0.0,  # separate Marketplace bill, excluded (see header)
    }
    usage = sum(v for k, v in lines.items() if k != "seats")
    overage = max(0.0, usage - VERCEL["usage_credit"])
    lines["usage_subtotal"] = usage
    lines["usage_credit_applied"] = -min(usage, VERCEL["usage_credit"])
    lines["total"] = lines["seats"] + overage
    return lines


def floo(w, builders):
    inv = w["invocations"]
    lines = {
        "cpu_serving": inv * w["active_cpu_seconds_each"] / 3600
                       * FLOO["cpu_serving_per_vcpu_hour"],
        "memory": inv * w["busy_seconds_each"] / 3600
                  * FLOO["service_memory_gib"] * FLOO["memory_per_gib_hour"],
        "builds": w["builds"] * w["build_minutes_each"] * w["build_vcpus"]
                  * FLOO["build_per_vcpu_minute"],
        "postgres_minimums": w["tools"] * FLOO["postgres_min_per_db_month"],
        "http_requests": inv / 1e6 * FLOO["http_per_million"],
        "cdn_egress": w["cdn_egress_gib"] * FLOO["cdn_egress_per_gib"],
    }
    usage_credits = sum(lines.values())
    if builders <= 5:
        plan, included = FLOO["pro_plan_per_month"], FLOO["pro_included_credits"]
    else:
        plan, included = FLOO["team_plan_per_month"], FLOO["team_included_credits"]
    extra = max(0.0, usage_credits - included) * FLOO["extra_credit_price"]
    lines["usage_credits"] = usage_credits
    lines["plan"] = plan
    lines["extra_credits"] = extra
    lines["total"] = plan + extra
    return lines


def show(label, lines):
    print(label)
    for key, value in lines.items():
        print(f"  {key:24s} {value:10.2f}")
    print()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tools", type=int, default=10)
    p.add_argument("--builders", type=int, default=5)
    p.add_argument("--invocations-per-tool", type=int, default=100_000)
    p.add_argument("--builds-per-tool", type=int, default=40)
    args = p.parse_args()

    w = portfolio(args.tools, args.invocations_per_tool, args.builds_per_tool)
    print(f"Portfolio: {args.tools} tools, {args.builders} builders, "
          f"{w['invocations']:,} invocations, {w['builds']} builds, one month\n")
    v = vercel(w, args.builders)
    f = floo(w, args.builders)
    show("Vercel Pro, listed prices, USD (database bill excluded)", v)
    show("Floo, listed prices, credits then USD (databases included)", f)
    print(f"Vercel total: ${v['total']:.2f}/mo   "
          f"Floo total: ${f['total']:.2f}/mo   "
          f"Difference: ${v['total'] - f['total']:.2f}/mo")
    print(f"Per tool: Vercel ${v['total'] / args.tools:.2f}   "
          f"Floo ${f['total'] / args.tools:.2f}")


if __name__ == "__main__":
    main()
