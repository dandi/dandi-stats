import csv
import io
import os
import re
import pandas as pd
import numpy as np
from dandi.dandiapi import DandiAPIClient
from dandi.metadata.util import extract_species
from collections import Counter, defaultdict
from tqdm import tqdm

client = DandiAPIClient()
client.dandi_authenticate()
dandisets = list(client.get_dandisets(embargoed=True, empty=False))

species_replacement = {
    "House mouse": "Mouse",
    "Mus musculus - House mouse": "Mouse",
    "Scotinomys teguina - Alston's brown mouse": "Mouse",
    "Rattus norvegicus - Norway rat": "Rat",
    "Brown rat": "Rat",
    "Rat; norway rat; rats; brown rat": "Rat",
    "Homo sapiens - Human": "Human",
    "Drosophila melanogaster - Fruit fly": "Fruit fly",
    "Cricetulus griseus - Cricetulus aureus": "Hamster",
    "Procambarus clarkii - Red swamp crayfish": "Crayfish",
    "Caenorhabditis elegans": "C. elegans",
    "Caenorhabditis elegans - Roundworm": "C. elegans",
    "Oryctolagus cuniculus - Rabbits": "Rabbit",
    "Ooceraea biroi - Clonal raider ant": "Ant",
    "Macaca mulatta - Rhesus monkey": "Macaque",
    "Rhesus monkey": "Macaque",
    "Macaca fascicularis - Cynomolgus monkeys": "Macaque",
    "Danio rerio - Zebra fish": "Zebra fish",
    "Danio rerio - Leopard danio": "Zebra fish",
    "Macaca nemestrina - Pig-tailed macaque": "Macaque",
    "Macaca nemestrina - Pigtail macaque": "Macaque",
    "Macaca nemestrina": "Macaque",
    "Rhesus macaque": "Macaque",
    "Callithrix jacchus - Common marmoset": "Marmoset",
    "Bos taurus - Cattle": "Cattle",
    "Sus scrofa domesticus - Domestic pig": "Pig"
}

# Species of Dandisets whose assets carry none: neither NWB files nor a
# participants.tsv with a species column. Map a Dandiset identifier to the
# species name as dandi-cli writes it (see `extract_species`), for example
# "000000": "Mus musculus - House mouse". The run prints the Dandisets that
# still have no species, to fill this in.
species_overrides = {
}

neurodata_replacement = {
    "extracellularephys": ["LFP", "Units", "ElectricalSeries"],
    "opticalphysiology": ["PlaneSegmentation", "TwoPhotonSeries", "ImageSegmentation"],
    "intracellularephys": ["PatchClampSeries", "VoltageClampSeries", "CurrentClampSeries"],
    "behavior": ["BehavioralEpochs", "BehavioralEvents", "BehavioralTimeSeries", "Position"],
    "eyetracking": ["EyeTracking", "PupilTracking"],
    "optogenetics": ["OptogeneticSeries"],
    "fiberphotometry": ["FiberPhotometryResponseSeries", "FiberPhotometryTable", "fiber photometry", "fiber photometry approach"],
}

microscopy_suffixes = [
    "2PE", "BF", "CARS", "CONF", "DIC", "DF", "FLUO", "MPE", "NLO",
    "OCT", "PC", "PLI", "SEM", "SPIM", "SR", "TEM", "XPCT", "uCT",
]
microscopy_pattern = re.compile(
    rf"_({'|'.join(microscopy_suffixes)})\.(ome\.tif|ome\.btf|ome\.zarr|tif|png)$"
)

def has_microscopy(metadata, assets):
    standards = [s.get("name", "") for s in metadata["assetsSummary"].get("dataStandard") or []]
    if not any("BIDS" in s or "NGFF" in s for s in standards):
        return False

    return any(microscopy_pattern.search(asset.path) for asset in assets)

def species_from_participants(assets):
    """
    The species of the first participant that has one in a BIDS
    participants.tsv among `assets`, the top-level table first, named as
    dandi-cli names species, or None.

    dandi-cli does not copy this column into the metadata of BIDS assets, so
    `assetsSummary.species` lacks it for Dandisets without NWB files. A table
    without the column is not taken to mean Homo sapiens, as BIDS would have
    it, since Dandisets of other species leave it out as well.
    """
    tables = sorted(
        (a for a in assets if a.path.rsplit("/", 1)[-1] == "participants.tsv"),
        key=lambda a: a.path.count("/"),
    )
    for asset in tables:
        try:
            content = b"".join(asset.get_download_file_iter()())
            rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter="\t"))
        except Exception:
            continue
        for row in rows:
            row = {(k or "").strip().lower(): v for k, v in row.items()}
            value = (row.get("species") or "").strip()
            if not value or value.lower() == "n/a":
                continue
            try:
                return extract_species({"species": value}).name
            except Exception:
                # A species dandi-cli does not know, or an NCBITaxon IRI it
                # could not look up: keep the value as written
                return value
    return None

data = defaultdict(list)
species_sources = Counter()
no_species = []
asset_sizes = defaultdict(int)
failed = []
for dandiset in tqdm(dandisets):
    try:
        if not dandiset.draft_version.size:
            continue
        metadata = dandiset.get_raw_metadata()
        assets = list(dandiset.get_assets())
        access = dandiset.embargo_status.name

        data["created"].append(dandiset.created.date())
        data["size"].append(dandiset.draft_version.size)
        data["access"].append(access)

        # Species: from the asset metadata (NWB files), else from
        # species_overrides, else from a BIDS participants.tsv
        species = metadata["assetsSummary"].get("species")
        if species:
            species_name, source = species[0]["name"], "asset metadata"
        elif species_name := species_overrides.get(dandiset.identifier):
            source = "species_overrides"
        elif species_name := species_from_participants(assets):
            source = "participants.tsv"
        else:
            source = "none"
            standards = [s.get("name", "") for s in metadata["assetsSummary"].get("dataStandard") or []]
            no_species.append((dandiset.identifier, access, ", ".join(standards) or "no data standard"))
        species_sources[source] += 1
        data["species"].append(species_name or np.nan)

        data["numberOfSubjects"].append(metadata["assetsSummary"].get("numberOfSubjects", np.nan))

        # Detect modalities by matching metadata values against neurodata_replacement
        modality_labels = list(metadata["assetsSummary"].get("variableMeasured") or [])
        modality_labels += metadata.get("keywords") or []
        for field in ("measurementTechnique", "approach"):
            for item in metadata["assetsSummary"].get(field) or []:
                modality_labels.append(item.get("name", ""))
        for item in metadata.get("about") or []:
            modality_labels.append(item.get("name", ""))
        modality_labels = {x.lower() for x in modality_labels}

        for modality, ndtypes in neurodata_replacement.items():
            data[modality].append(any(x.lower() in modality_labels for x in ndtypes))
        data["microscopy"].append(has_microscopy(metadata, assets))

        for asset in assets:
            asset_sizes[(asset.modified.strftime("%Y-%m"), access)] += asset.size
    except Exception as e:
        failed.append((dandiset.identifier, repr(e)))

if failed:
    print(f"Skipped {len(failed)} dandiset(s) due to errors:")
    for identifier, err in failed:
        print(f"  {identifier}: {err}")

print("Species taken from:", ", ".join(f"{k} {v}" for k, v in species_sources.most_common()))
if no_species:
    print(f"{len(no_species)} dandiset(s) have no species; add them to species_overrides:")
    for identifier, access, standards in no_species:
        print(f"  {identifier} ({access}): {standards}")

df = pd.DataFrame(data)
df = df.sort_values(
    ["access", "created"],
    key=lambda col: col == "EMBARGOED" if col.name == "access" else col,
).reset_index(drop=True)
df["species"] = df["species"].replace(species_replacement)

# shorten unmapped "Latin - Common" species names to fit the plot
def common_name(name):
    if isinstance(name, str) and " - " in name:
        common = name.split(" - ", 1)[1]
        return common[:1].upper() + common[1:]
    return name

df["species"] = df["species"].map(common_name)

# Number of Dandisets created (plot B) and bytes of assets created/updated (plot C) per month
df["period"] = pd.to_datetime(df["created"]).dt.to_period("M").astype(str)
number_added = df.groupby(["period", "access"]).size()
size_added = pd.Series(asset_sizes, dtype="int64")
size_added.index.names = ["period", "access"]
timeseries = (
    pd.DataFrame({"number_added": number_added, "size_added": size_added})
      .fillna(0)
      .astype("int64")
      .sort_index()
      .reset_index()
)
os.makedirs("data", exist_ok=True)
timeseries.to_csv("data/timeseries.csv", index=False)

# Create summaries for plots C-F
def histogram_by_access(values, edges):
    rows = []
    for access in ("OPEN", "EMBARGOED"):
        mask = (df["access"] == access) & values.notna()
        counts, _ = np.histogram(values[mask], bins=edges)
        for i, count in enumerate(counts):
            rows.append({
                "bin_left": round(edges[i], 2),
                "bin_right": round(edges[i + 1], 2),
                "access": access,
                "count": int(count),
            })
    return pd.DataFrame(rows)

size_edges = np.linspace(2, 16, 29)
log_size = np.log10(df["size"].where(df["size"] > 0))
histogram_by_access(log_size, size_edges).to_csv("data/sizes.csv", index=False)

subject_edges = np.linspace(0, 4, 31)
log_subjects = np.log10(df["numberOfSubjects"].where(df["numberOfSubjects"] > 0))
histogram_by_access(log_subjects, subject_edges).to_csv("data/subjects.csv", index=False)

(
    df.dropna(subset=["species"])
      .groupby(["species", "access"])
      .size()
      .reset_index(name="count")
      .to_csv("data/species.csv", index=False)
)

modality_cols = list(neurodata_replacement) + ["microscopy"]
(
    df[modality_cols + ["access"]]
      .melt(id_vars="access", var_name="modality", value_name="present")
      .query("present")
      .groupby(["modality", "access"])
      .size()
      .reset_index(name="count")
      .to_csv("data/modalities.csv", index=False)
)

