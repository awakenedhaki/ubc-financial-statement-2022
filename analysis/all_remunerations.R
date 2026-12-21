# Distribution of all FY22 remunerations.
#
# Reads data/processed/all_remunerations.csv and writes the histogram and the
# first-digit (Benford) plot to figures/. Run with `make figures`.

library(here)
library(scales)
library(tidyverse)

update_geom_defaults("bar", list(color = "black", fill = "salmon"))
theme_set(theme_minimal())

DATA <- here("data", "processed")

remunerations <- read_csv(here(DATA, "all_remunerations.csv"))

# Top 10 remunerations (printed to the console)
remunerations %>%
  arrange(desc(remuneration)) %>%
  head(n = 10)

# Top 10 expenses (printed to the console)
remunerations %>%
  arrange(desc(expenses)) %>%
  head(n = 10)

# Histogram of remunerations, with a line at the median
remuneration_histogram <- remunerations %>%
  ggplot(aes(x = remuneration)) +
  geom_histogram() +
  geom_vline(aes(xintercept = median(remuneration))) +
  scale_x_continuous(breaks = seq(0, 1e6, 1e5), label = label_dollar()) +
  scale_y_continuous(label = label_comma())

ggsave(
  filename = "all_remuneration_distribution.svg",
  path = here("figures"),
  plot = remuneration_histogram, device = "svg",
  width = 10, height = 4, units = "in", scale = 1, dpi = 300
)

# Share of remunerations by first digit (Benford's law). Only amounts above
# 75,000 CAD are published, so digits 7-9 and 1 are over-represented by design.
benford <- remunerations %>%
  mutate(remuneration = str_extract(remuneration, pattern = boundary("character"))) %>%
  count(first_digit = remuneration) %>%
  mutate(percent = n / sum(n)) %>%
  ggplot(aes(x = first_digit, y = percent)) +
  geom_col() +
  geom_text(aes(label = percent(percent, accuracy = 0.01)), vjust = -0.5) +
  scale_y_continuous(label = label_percent()) +
  expand_limits(y = c(0, .6))

ggsave(
  filename = "all_remuneration_benford.svg",
  path = here("figures"),
  plot = benford, device = "svg",
  width = 7, height = 3, units = "in", scale = 1, dpi = 300
)
