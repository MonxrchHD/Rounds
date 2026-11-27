from pypdf import PdfReader

from rounds.cleaning import clean_pages, find_abbreviations
from rounds.embedding import load_model

model = load_model()
reader = PdfReader("data/atlas_vol1.pdf")
page_texts = [page.extract_text() for page in reader.pages]


def count_tokens(text):
    return len(model.tokenizer.tokenize(text))


pages = clean_pages(page_texts)
abbreviations = find_abbreviations("\n".join(pages))
print(len(abbreviations))
for abbr, phrase in sorted(abbreviations.items()):
    print(f"{abbr:<8} {phrase}")
