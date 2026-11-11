/*
 * Mine Dispatch strings.
 * Mongolian follows the Target Design v1 canvas ("Уурхайн диспетчер UX").
 * The wording is provisional until the mine words check, so every
 * Dispatch string lives here and nowhere in components.
 * Placeholders use {name}.
 */

export const dispatchTranslations = {
  EN: {
    module: {
      dispatch: "Mine Dispatch",
      admin: "Administration",
    },
    nav: {
      operations: "OPERATIONS",
      records: "RECORDS",
      analysis: "ANALYSIS & REPORTS",
      setup: "SETUP",
      home: "Dispatch home",
    },
    home: {
      eyebrow: "MINE MANAGER AI · MODULE",
      title: "Mine Dispatch",
      lead: "Plan each shift, assign trucks to excavators, record loads and delays from the field, and approve the shift report. Works without Core Intelligence or Fuel Management, and without GPS.",
      building: "The module is switched on for this site. Setup and the shift pages are being added in the next build phases.",
      notLicensed: "Mine Dispatch is not enabled for this site. Ask your Mine Manager AI contact to switch it on.",
      phoneLater: "Phone screens for load checkers come in a later phase. Until then, the dispatcher records loads.",
    },
  },
  MN: {
    module: {
      dispatch: "Уурхайн диспетчер",
      admin: "Систем удирдлага",
    },
    nav: {
      operations: "ҮЙЛ АЖИЛЛАГАА",
      records: "БҮРТГЭЛ",
      analysis: "ШИНЖИЛГЭЭ, ТАЙЛАН",
      setup: "ТОХИРГОО",
      home: "Диспетчерийн нүүр",
    },
    home: {
      eyebrow: "MINE MANAGER AI · МОДУЛЬ",
      title: "Уурхайн диспетчер",
      lead: "Ээлжийн төлөвлөгөө гаргах, машиныг экскаваторт хуваарилах, рейс ба зогсолтыг талбай дээрээс бүртгэх, ээлжийн тайланг батлах. Core Intelligence болон Түлшний модульгүйгээр, GPS төхөөрөмжгүйгээр ажиллана.",
      building: "Энэ талбайд модуль идэвхжсэн. Тохиргоо ба ээлжийн хуудсууд дараагийн шатуудад нэмэгдэнэ.",
      notLicensed: "Энэ талбайд Уурхайн диспетчер идэвхжээгүй байна. Mine Manager AI-ийн холбоо барих хүндээ хандана уу.",
      phoneLater: "Ачилтын бүртгэгчийн утасны дэлгэц дараагийн шатанд нэмэгдэнэ. Түүнийг хүртэл ачилтыг диспетчер бүртгэнэ.",
    },
  },
};
