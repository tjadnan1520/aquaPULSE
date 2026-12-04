"""Write the labelled complaint phrases. All phrases are written by the project team (synthetic).

report_train.csv: template phrases x place names.
report_test.csv : separately worded phrases that are not used in training.
"""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACES = ["", "Mirpur 10 ", "Dhanmondi ", "Beribadh ", "Uttara ", "ধানমন্ডি ", "মিরপুর "]

TRAIN = {
    "no_water": [
        "no water", "no water since morning", "water supply is off", "line is completely dry", "tap is dry all day",
        "we are not getting water", "water has stopped", "no supply tonight", "পানি নেই", "পানি আসে না",
        "সকাল থেকে পানি বন্ধ", "কলে এক ফোঁটা পানি নেই", "পানি সরবরাহ বন্ধ", "সারারাত পানি পাইনি",
        "pani nai", "pani nei sokal theke", "pani ase na", "water nai", "line e pani bondho", "kol shukna",
    ],
    "low_pressure": [
        "low pressure", "water pressure is very low", "only a trickle from the tap", "weak water flow",
        "pressure dropped badly", "water is coming very slowly", "tank does not fill, pressure weak",
        "পানির চাপ কম", "চাপ একদম কম", "পানি খুব অল্প আসছে", "কলে পানি ধীরে পড়ছে", "প্রেশার নেই বললেই চলে",
        "pani kom", "chap khub kom", "pressure kom", "pani aste aste porche", "matro trickle", "shower e pani kom",
    ],
    "visible_leak": [
        "water leaking from pipe", "pipe burst on the road", "leak near the main line", "water gushing out of the ground",
        "broken pipe, water everywhere", "continuous leakage from joint", "road is flooding from a broken main",
        "পাইপ ফেটে পানি বের হচ্ছে", "রাস্তায় পাইপ লিক করছে", "মাটির নিচ থেকে পানি উঠছে", "লাইন ফেটে গেছে",
        "পাইপের জোড়া থেকে পানি পড়ছে", "pipe phete pani ber hocche", "rastay pipe leak", "line leak korche",
        "main pipe vanga pani porche",
    ],
    "other": [
        "bill is too high this month", "meter reading is wrong", "water smells bad", "water is dirty and brown",
        "when will the new connection be given", "drain is blocked and waterlogging", "thank you the service is good",
        "electricity is gone", "garbage not collected", "বিল অনেক বেশি এসেছে", "পানিতে দুর্গন্ধ", "ময়লা ঘোলা পানি",
        "নতুন সংযোগ কবে পাব", "বৃষ্টিতে জলাবদ্ধতা", "bill beshi asche", "meter reading vul", "pani te gondho",
        "road kharap",
    ],
}

TEST = {
    "no_water": [
        "Not a single drop since yesterday", "our building has zero water", "supply completely cut off here",
        "বাসায় পানি একেবারেই নাই", "দুই দিন ধরে পানি পাচ্ছি না", "kalke theke pani pai nai", "pani ekdom bondho",
        "WASA line dry", "help no water at all", "ট্যাপে পানি নেই",
    ],
    "low_pressure": [
        "pressure is poor in our lane", "flow from tap is really weak today", "barely any pressure upstairs",
        "পানির প্রেশার অনেক কম", "খুব ধীরে পানি আসছে", "panir chap nai bollei chole", "olpo olpo pani ashtese",
        "low water pressure near the school", "চাপ কমে গেছে", "pressure weak in the morning",
    ],
    "visible_leak": [
        "a pipe is leaking beside the mosque", "water spraying from a cracked pipe", "burst main near the market",
        "রাস্তার পাশে পাইপ ফেটে গেছে", "পাইপ থেকে অনবরত পানি পড়ছে", "pipe leak hoye rasta bhije geche",
        "line phete gese", "leakage at the valve", "ground water bubbling up from pipeline", "লিক হচ্ছে পাইপে",
    ],
    "other": [
        "my bill doubled", "the water looks muddy", "how do I apply for a connection", "street light broken",
        "বিলে ভুল আছে", "পানি থেকে গন্ধ আসছে", "ড্রেন বন্ধ হয়ে আছে", "meter ta noshto bill vul",
        "office hours please", "moshar upodrob",
    ],
}


def write(name: str, rows: list) -> None:
    with open(HERE / name, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["text", "label"])
        writer.writerows(rows)
    print(name, len(rows))


if __name__ == "__main__":
    write("report_train.csv", [(f"{place}{phrase}", label) for label, phrases in TRAIN.items()
                               for phrase in phrases for place in PLACES])
    write("report_test.csv", [(phrase, label) for label, phrases in TEST.items() for phrase in phrases])
