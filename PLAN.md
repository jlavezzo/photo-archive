Set up a python CLI project
For a provided dirctory, find the files in the directory

For files with exension jpg, identify pairs of files.  Pairs of files start with the same filename, but the back has _001 at the end of the filename.
Example: 
Front: PhotoArchive2026-12-20_154743.jpg
Back: PhotoArchive2026-12-20_154743_001.jpg

Front: PhotoArchive2026-12-20_154838.jpg
Back: PhotoArchive2026-12-20_154838_001.jpg

Pass each image through python tesseract OCR.  Ask me if you have questions about this tool choice or have another suggestion for a light, effective OCR to identify English text in photos.

Collect all text from both sides of a photo.
Remove duplicates.

expect the back side of the photo to have an accession term and number.
EX:
LAVEZZO 10005
MALAWI 10800

The acession numbers are 5 digits. The smallest is 10001.

Given text extracted from a front and back pair of images with established accession term and number, rename the pair of images 
Front: `[Accession term]_[Accession number]_a.jpg`
Back: `[Accession term]_[Accession number]_b.jpg`

Create a companion text file named `[Accession term] [Accession number].txt`
containing OCR text from both sides except for the accession term and number.
Only include OCR lines containing a date or English word. Do not create the
text file when no lines qualify.

There's an example input directory at 
/Users/jlavezzo/Documents/PhotoArchive

User should be able to run a local shell script like this
`photo-archive.sh -i /Users/jlavezzo/Documents/PhotoArchive`
and expect a venv to be set up with necessary requirements installed.

Ask me any clarifying questions