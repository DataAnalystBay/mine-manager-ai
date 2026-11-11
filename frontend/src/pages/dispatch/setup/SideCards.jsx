import { Chip } from "../components/ui";
import useDispatchText from "../useDispatchText";

/* 08 Setup · right column when nothing is being edited: data sources and licence. */

const STATUS_TONE = {
  connected: "ok",
  ready: "ok",
  not_connected: undefined,
  not_licensed: undefined,
  not_built: "info",
};

export default function SideCards({ sources, coreOn }) {
  const { d } = useDispatchText();

  const detail = (source) =>
    source.key === "driver_phone" && source.detail
      ? d("sources.details.driver_phone", { with: source.detail.trucks_with_phone, trucks: source.detail.trucks })
      : d(`sources.details.${source.key}`);

  return (
    <>
      <section className="dp-card" aria-labelledby="dp-sources-title">
        <div className="dp-card__head">
          <h2 className="dp-h2" id="dp-sources-title">{d("sources.title")}</h2>
        </div>
        <ul className="dp-sources">
          {(sources || []).map((source) => (
            <li key={source.key}>
              <div>
                <strong>{d(`sources.names.${source.key}`)}</strong>
                <div className="dp-muted">{detail(source)}</div>
              </div>
              <Chip tone={STATUS_TONE[source.status]}>{d(`sources.statuses.${source.status}`)}</Chip>
            </li>
          ))}
        </ul>
      </section>
      <section className="dp-card" aria-labelledby="dp-licence-title">
        <div className="dp-card__head">
          <h2 className="dp-h2" id="dp-licence-title">{d("setup.licence.title")}</h2>
        </div>
        <div className="dp-card__body">
          <strong>{d("setup.licence.active")}</strong>
          <div className="dp-muted">{coreOn ? d("setup.licence.withCore") : d("setup.licence.withoutCore")}</div>
        </div>
      </section>
    </>
  );
}
