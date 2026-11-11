import CheckIcon from "@mui/icons-material/Check";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import HighlightOffIcon from "@mui/icons-material/HighlightOff";

import useFuelText from "./useFuelText";

/*
 * The M1/M2 status line: green "Looks right", orange warning
 * (can save, a supervisor reviews) or red blocked (cannot save).
 * Wording is neutral: it describes the reading, never the person.
 */

function FillCheckMessage({ check, error, checking, equipment }) {
  const { t, n, errorText, rateUnit } = useFuelText();

  if (error) {
    return (
      <div role="alert" className="fuel-alert is-red">
        <HighlightOffIcon fontSize="small" aria-hidden="true" />
        <span>{errorText(error)}</span>
      </div>
    );
  }

  if (!check) {
    return checking ? (
      <div role="status" className="fuel-note">{t("fill.checking")}</div>
    ) : null;
  }

  if (check.blocked) {
    return (
      <div role="alert" className="fuel-alert is-red">
        <HighlightOffIcon fontSize="small" aria-hidden="true" />
        <span>
          <strong>{t("fill.blockedTitle")}</strong>
          {t(`errors.${check.block_code}`)}
        </span>
      </div>
    );
  }

  const unit = equipment?.usage_meter === "km" ? t("units.km") : t("units.h");
  const sinceLine =
    check.rate_since_last !== null && check.rate_since_last !== undefined
      ? t("fill.since", {
          delta: n(check.meter_since_last),
          unit,
          rate: n(check.rate_since_last),
          rateUnit: rateUnit(check.rate_unit),
        })
      : null;

  if (check.flags.length > 0) {
    return (
      <div role="alert" className="fuel-alert is-orange">
        <WarningAmberIcon fontSize="small" aria-hidden="true" />
        <span>
          <strong>{t("fill.warnTitle")}</strong>
          {check.flags.map((flag) => (
            <span key={flag} style={{ display: "block" }}>
              {t(`flags.${flag}`)}
            </span>
          ))}
          <span style={{ display: "block", marginTop: 4 }}>{t("fill.warnReview")}</span>
        </span>
      </div>
    );
  }

  return (
    <div role="status" className="fuel-alert is-green">
      <CheckIcon fontSize="small" aria-hidden="true" />
      <span>
        <strong>{t("fill.looksRight")}</strong>
        {sinceLine || t("fill.firstFill")}
        {check.baseline ? (
          <span style={{ display: "block" }}>
            {t("fill.expected", { baseline: n(check.baseline), rateUnit: rateUnit(check.rate_unit) })}
          </span>
        ) : null}
      </span>
    </div>
  );
}

export default FillCheckMessage;
