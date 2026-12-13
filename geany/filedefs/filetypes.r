# Merge into Geany's user filetypes.r. Open a project rooted at the R project.
# Only use Execute with trusted script and directory names. Geany uses a shell.
[indentation]
width=2
type=0

[build-menu]
EX_00_LB=Run R file from project root
EX_00_CM=/usr/bin/Rscript "%d/%f"
EX_00_WD=%p
