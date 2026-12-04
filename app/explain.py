"""Template explanations. Every number comes from stored evidence; nothing is generated freely."""

_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def bn(value) -> str:
    return str(value).translate(_BN_DIGITS)


def evidence_lines(item: dict) -> list[str]:
    roles, lines = item["roles"], []
    temporal = roles["temporal"]
    if temporal["available"]:
        e = temporal["evidence"]
        lines.append(f"Night flow {e['night_flow_kl_h']} kL/h vs baseline {e['night_flow_baseline']} "
                     f"({e['night_flow_change_pct']:+}%); apparent loss {e['apparent_loss_kl']} kL/day "
                     f"vs {e['apparent_loss_baseline_kl']} (observed {e['observation_ts']})")
    if temporal["available"] and temporal["evidence"].get("excess_loss_band_kl_day"):
        low, high = temporal["evidence"]["excess_loss_band_kl_day"]
        lines.append(f"Estimated loss above normal: about {low}-{high} kL/day (needs verification)")
    hydraulic = roles["hydraulic"]
    if hydraulic["available"]:
        e = hydraulic["evidence"]
        if e["pressure_event"]:
            p = e["pressure_event"]
            lines.append(f"Pressure event {p['event_id']}: {p['severity']}, {p['pressure_kpa']} kPa, "
                         f"{'ongoing' if p['ongoing'] else 'ended'}")
        for order in e["work_orders"]:
            lines.append(f"{order['wo_id']} ({order['type']}) {order['status']} for {order['age_days']} days")
    reports = roles["reports"]
    if reports["available"] and reports["evidence"]["raw_reports"]:
        e = reports["evidence"]
        lines.append(f"{e['raw_reports']} citizen reports in {e['window_hours']}h, "
                     f"{e['unique_reports']} after removing duplicates")
    impact = roles["impact"]
    if impact["available"]:
        for site in impact["evidence"]["critical_sites"]:
            lines.append(f"{site['type'].title()} within {site['distance_m']} m: {site['name']}")
    return lines


def bangla_alert(item: dict) -> str:
    headline = ("এলাকায় এখন বিশেষ কোনো অস্বাভাবিক ধারা ধরা পড়েনি।" if item["recommended_action"] == "monitor"
                else "এলাকায় অস্বাভাবিক অবস্থা যাচাই করা প্রয়োজন।")
    roles, parts = item["roles"], [f"{item['dma_id']} ({item['name']}) {headline}"]
    reports = roles["reports"]
    if reports["available"] and reports["evidence"]["raw_reports"]:
        e = reports["evidence"]
        parts.append(f"গত {bn(e['window_hours'])} ঘণ্টায় {bn(e['raw_reports'])}টি অভিযোগ এসেছে, "
                     f"ডুপ্লিকেট বাদে {bn(e['unique_reports'])}টি।")
    temporal = roles["temporal"]
    if temporal["available"]:
        change = temporal["evidence"]["night_flow_change_pct"]
        if change >= 5:
            parts.append(f"রাতে পানির প্রবাহ স্বাভাবিকের চেয়ে {bn(round(change))}% বেশি।")
        else:
            parts.append("রাতের পানির প্রবাহ প্রায় স্বাভাবিক।")
    hydraulic = roles["hydraulic"]
    if hydraulic["available"] and hydraulic.get("stale"):
        minutes = hydraulic["evidence"]["feed_age_minutes"]
        parts.append(f"পানির চাপ মাপার সেন্সর থেকে {bn(minutes)} মিনিট ধরে নতুন তথ্য আসছে না।")
    level = "বেশি" if item["confidence"] >= 0.75 else "মাঝারি" if item["confidence"] >= 0.55 else "কম"
    parts.append(f"এই মূল্যায়নের ওপর আস্থা {level}।")
    next_step = {
        "acoustic_survey": "খননের আগে শব্দ শনাক্তকারী যন্ত্র দিয়ে পাইপ যাচাই করতে দল পাঠান।",
        "field_verification": "আগে মাঠে গিয়ে যাচাই করুন; অভিযোগ মানেই লিক নিশ্চিত নয়।",
        "meter_audit": "মিটার ও বিলিং তথ্য পরীক্ষা করুন।",
        "dma_review": "এলাকার পানির চাহিদা পর্যালোচনা করুন।",
        "monitor": "পর্যবেক্ষণ চালিয়ে যান।",
        "manual_review": "একজন কর্মকর্তা নিজে যাচাই করে সিদ্ধান্ত নিন।",
    }[item["recommended_action"]]
    parts.append(f"পরবর্তী নিরাপদ পদক্ষেপ: {next_step}")
    return " ".join(parts)
