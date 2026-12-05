# Data provenance

`raw/` preserves the available EIA source workbooks, original BLS API JSON
responses, and the supplied certification workbook without modifying their bytes.
`clean/` contains the prepared monthly modeling workbook, employment extract,
cleaned certification workbook, and quarterly certification counts used by the analysis.

The source workbooks and registry snapshot were supplied for this project.
The current code reproduces aggregation, model estimation, tables, figures, and
forecasts from the included prepared inputs. It does not rebuild the prepared
monthly workbook or certification deduplication from raw files. Four documented
same-site pairs were merged in the cleaned certification workbook, retaining all
176 source IDs as 172 projects. Counts use each linked project's earliest date.

Original NOAA downloads are not present in this working folder. The included
modeling workbook retains the weather values used in the paper. Obtain original
weather data from NOAA's Climate at a Glance / climate divisional dataset; the
historical download manifest records source URLs and retrieval information. Its
older folder paths describe the original download layout, not this repository.
Do not replace the saved inputs with newer releases when reproducing this paper.
