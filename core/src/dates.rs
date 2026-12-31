//! The clock, and UTC calendar arithmetic (days to date and back as Howard Hinnant's civil_from_days).
use std::fmt;
use std::str::FromStr;
#[cfg(target_arch = "wasm32")]
use std::time::Duration;
#[cfg(not(target_arch = "wasm32"))]
pub(crate) use std::time::Instant;

/// The clock of std panics in a browser: there it is the one of the page.
#[cfg(target_arch = "wasm32")]
#[derive(Clone, Copy)]
pub(crate) struct Instant(f64);

#[cfg(target_arch = "wasm32")]
impl Instant {
    pub fn now() -> Instant {
        Instant(js_sys::Date::now())
    }

    pub fn elapsed(self) -> Duration {
        Duration::from_millis((js_sys::Date::now() - self.0).max(0.0) as u64)
    }
}

/// Seconds since 1970.
pub fn now() -> i64 {
    #[cfg(target_arch = "wasm32")]
    return (js_sys::Date::now() / 1000.0) as i64;
    #[cfg(not(target_arch = "wasm32"))]
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_secs() as i64)
}

/// A calendar month, in UTC. Written and read as "2026-12".
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Month {
    pub year: i32,
    pub month: u32,
}

impl Month {
    /// The month of a Unix time.
    pub fn of(secs: i64) -> Month {
        let (year, month, _) = civil_from_days(secs.div_euclid(86_400));
        Month {
            year: year as i32,
            month,
        }
    }

    /// The Unix time of its first second.
    pub fn start(self) -> i64 {
        // the year runs from March, so the leap day is its last
        let year = i64::from(self.year) - i64::from(self.month <= 2);
        let (era, year_of_era) = (year.div_euclid(400), year.rem_euclid(400));
        let day_of_year = (153 * i64::from((self.month + 9) % 12) + 2) / 5;
        let day_of_era = year_of_era * 365 + year_of_era / 4 - year_of_era / 100 + day_of_year;
        (era * 146_097 + day_of_era - 719_468) * 86_400
    }

    pub fn next(self) -> Month {
        match self.month {
            12 => Month {
                year: self.year + 1,
                month: 1,
            },
            month => Month {
                year: self.year,
                month: month + 1,
            },
        }
    }
}

impl fmt::Display for Month {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:04}-{:02}", self.year, self.month)
    }
}

impl FromStr for Month {
    type Err = String;

    fn from_str(text: &str) -> Result<Month, String> {
        let digits = |t: &str| t.bytes().all(|b| b.is_ascii_digit());
        text.split_once('-')
            .filter(|(y, m)| y.len() == 4 && m.len() == 2 && digits(y) && digits(m))
            .and_then(|(y, m)| {
                Some(Month {
                    year: y.parse().ok()?,
                    month: m.parse().ok().filter(|m| (1..=12).contains(m))?,
                })
            })
            .ok_or_else(|| format!("bad month: {text:?}"))
    }
}

/// Year, month and day of a day counted from 1970-01-01.
fn civil_from_days(days: i64) -> (i64, u32, u32) {
    let z = days + 719_468;
    let (era, day_of_era) = (z.div_euclid(146_097), z.rem_euclid(146_097));
    let year_of_era =
        (day_of_era - day_of_era / 1460 + day_of_era / 36_524 - day_of_era / 146_096) / 365;
    let day_of_year = day_of_era - (365 * year_of_era + year_of_era / 4 - year_of_era / 100);
    let month_from_march = (5 * day_of_year + 2) / 153;
    let day = day_of_year - (153 * month_from_march + 2) / 5 + 1;
    let month = if month_from_march < 10 {
        month_from_march + 3
    } else {
        month_from_march - 9
    };
    let year = year_of_era + era * 400 + i64::from(month <= 2);
    (year, month as u32, day as u32)
}

/// `YYYY-MM-DDTHH:MM:SSZ` of a Unix time, in UTC.
pub fn utc_date(secs: u64) -> String {
    let rest = secs % 86_400;
    let (year, month, day) = civil_from_days((secs / 86_400) as i64);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rest / 3600,
        rest % 3600 / 60,
        rest % 60
    )
}

#[cfg(test)]
mod tests {
    use super::utc_date;

    #[test]
    fn test_utc_date() {
        assert_eq!(utc_date(0), "1970-01-01T00:00:00Z");
        assert_eq!(utc_date(951_782_400), "2000-02-29T00:00:00Z"); // a leap day
        assert_eq!(utc_date(1_000_000_000), "2001-09-09T01:46:40Z");
        assert_eq!(utc_date(1_798_761_599), "2026-12-31T23:59:59Z"); // the end of a year
        assert_eq!(utc_date(4_107_542_400), "2100-03-01T00:00:00Z"); // 2100 is no leap year
    }
}
