import type { LangCode } from './types';

export interface Translations {
  appName: string;
  tagline: string;
  volunteer: string;
  demoSimulator: string;
  planMyRun: string;
  impactCard: string;
  awsProof: string;
  reset: string;
  activityLog: string;
  syncWeather: string;
  snow: string;
  availableBundles: string;
  activeDeliveries: string;
  urgentShelters: string;
  peopleCovered: string;
  myActiveDeliveries: string;
  collectionPoints: string;
  nearbyShelters: string;
  all: string;
  available: string;
  claimed: string;
  delivered: string;
  blanket: string;
  jacket: string;
  thermalKit: string;
  claim: string;
  releaseClaim: string;
  deliver: string;
  redirect: string;
  remaining: string;
  fulfilled: string;
  recommended: string;
  whyThisShelter: string;
  simulateNeedChange: string;
  setNeedZero: string;
  raiseUrgency: string;
  dropTemp3C: string;
  underTheHood: string;
  noActiveDeliveries: string;
  noBundlesMatch: string;
  apiDown: string;
  retry: string;
  fireDoubleClaim: string;
  raceStorm: string;
  runFullDemo: string;
  warmthNights: string;
  downloadPng: string;
  shortTtlReset: string;
  modeAws: string;
  modeLocal: string;
}

export const TRANSLATIONS: Record<LangCode, Translations> = {
  en: {
    appName: 'Blanket Run',
    tagline: 'Winter Relief Coordination on AWS',
    volunteer: 'Volunteer',
    demoSimulator: 'Demo Simulator',
    planMyRun: 'Plan my Run',
    impactCard: 'Impact',
    awsProof: 'AWS Proof',
    reset: 'Reset',
    activityLog: 'Activity Log',
    syncWeather: 'Sync live temps',
    snow: 'Snow',
    availableBundles: 'Available Bundles',
    activeDeliveries: 'Active Deliveries',
    urgentShelters: 'Urgent Shelters',
    peopleCovered: 'People Covered',
    myActiveDeliveries: 'My Active Deliveries',
    collectionPoints: 'Collection Points',
    nearbyShelters: 'Nearby Shelters',
    all: 'All',
    available: 'Available',
    claimed: 'Claimed',
    delivered: 'Delivered',
    blanket: 'Blanket',
    jacket: 'Jacket',
    thermalKit: 'Thermal Kit',
    claim: 'Claim',
    releaseClaim: 'Release Claim',
    deliver: 'Deliver',
    redirect: '1-Click Redirect',
    remaining: 'remaining',
    fulfilled: 'fulfilled',
    recommended: 'Recommended',
    whyThisShelter: 'Why?',
    simulateNeedChange: 'Simulate Need Change',
    setNeedZero: 'Need → 0',
    raiseUrgency: 'Urgency ↑',
    dropTemp3C: 'Temp → 3°C',
    underTheHood: 'Under the hood',
    noActiveDeliveries: 'No active deliveries claimed by you right now.',
    noBundlesMatch: 'No bundles match the selected filters.',
    apiDown: 'Unable to reach Blanket Run API.',
    retry: 'Retry',
    fireDoubleClaim: 'Fire Double Claim',
    raceStorm: 'Race Storm (20)',
    runFullDemo: 'Run Full Demo Script',
    warmthNights: 'Warmth Nights',
    downloadPng: 'Download Impact Card (PNG)',
    shortTtlReset: 'Reset (90s TTL)',
    modeAws: 'AWS LIVE',
    modeLocal: 'LOCAL STORE',
  },
  hi: {
    appName: 'ब्लैंकेट रन',
    tagline: 'AWS पर शीतकालीन राहत समन्वय',
    volunteer: 'स्वयंसेवक',
    demoSimulator: 'डेमो सिम्युलेटर',
    planMyRun: 'मेरा रूट प्लान करें',
    impactCard: 'प्रभाव',
    awsProof: 'AWS प्रमाण',
    reset: 'रीसेट',
    activityLog: 'गतिविधि लॉग',
    syncWeather: 'लाइव तापमान सिंक',
    snow: 'बर्फ',
    availableBundles: 'उपलब्ध बंडल',
    activeDeliveries: 'सक्रिय डिलीवरी',
    urgentShelters: 'अत्यावश्यक आश्रय',
    peopleCovered: 'मदद मिले लोग',
    myActiveDeliveries: 'मेरी सक्रिय डिलीवरी',
    collectionPoints: 'संग्रह केंद्र',
    nearbyShelters: 'नज़दीकी आश्रय गृह',
    all: 'सभी',
    available: 'उपलब्ध',
    claimed: 'क्लेम किया गया',
    delivered: 'वितरित',
    blanket: 'कंबल',
    jacket: 'जैकेट',
    thermalKit: 'थर्मल किट',
    claim: 'क्लेम करें',
    releaseClaim: 'क्लेम छोड़ें',
    deliver: 'डिलीवर करें',
    redirect: 'तुरंत रीडायरेक्ट',
    remaining: 'बाकी',
    fulfilled: 'पूरा हुआ',
    recommended: 'अनुशंसित',
    whyThisShelter: 'क्यों?',
    simulateNeedChange: 'ज़रूरत बदलें (सिमुलेट)',
    setNeedZero: 'ज़रूरत → 0',
    raiseUrgency: 'गंभीरता ↑',
    dropTemp3C: 'ताप → 3°C',
    underTheHood: 'तकनीकी विवरण',
    noActiveDeliveries: 'अभी आपके पास कोई सक्रिय डिलीवरी नहीं है।',
    noBundlesMatch: 'फ़िल्टर से कोई बंडल नहीं मिला।',
    apiDown: 'Blanket Run API से कनेक्ट नहीं हो सका।',
    retry: 'फिर से कोशिश करें',
    fireDoubleClaim: 'डबल क्लेम चलाएँ',
    raceStorm: 'रेस स्टॉर्म (20)',
    runFullDemo: 'पूरा डेमो चलाएँ',
    warmthNights: 'गर्म रातें',
    downloadPng: 'इम्पैक्ट कार्ड डाउनलोड (PNG)',
    shortTtlReset: 'रीसेट (90s TTL)',
    modeAws: 'AWS लाइव',
    modeLocal: 'लोकल स्टोर',
  },
  ta: {
    appName: 'பிளாங்கெட் ரன்',
    tagline: 'AWS-இல் குளிர்கால நிவாரண ஒருங்கிணைப்பு',
    volunteer: 'தன்னார்வலர்',
    demoSimulator: 'டெமோ சிமுலேட்டர்',
    planMyRun: 'எனது வழித் திட்டம்',
    impactCard: 'தாக்கம்',
    awsProof: 'AWS ஆதாரம்',
    reset: 'மீட்டமை',
    activityLog: 'செயல்பாட்டு பதிவு',
    syncWeather: 'வெப்பநிலை ஒத்திசை',
    snow: 'பனி',
    availableBundles: 'கிடைக்கும் தொகுப்புகள்',
    activeDeliveries: 'செயலில் உள்ளவை',
    urgentShelters: 'அவசர முகாம்கள்',
    peopleCovered: 'உதவி பெற்றோர்',
    myActiveDeliveries: 'எனது செயலில் உள்ள விநியோகங்கள்',
    collectionPoints: 'சேகரிப்பு மையங்கள்',
    nearbyShelters: 'அருகிலுள்ள முகாம்கள்',
    all: 'அனைத்தும்',
    available: 'கிடைக்கிறது',
    claimed: 'கோரப்பட்டது',
    delivered: 'வழங்கப்பட்டது',
    blanket: 'போர்வை',
    jacket: 'ஜாக்கெட்',
    thermalKit: 'வெப்பக் கருவி',
    claim: 'கோருக',
    releaseClaim: 'விட்டுவிடு',
    deliver: 'வழங்கு',
    redirect: 'உடன் திசைதிருப்பு',
    remaining: 'மீதம்',
    fulfilled: 'நிறைவேறியது',
    recommended: 'பரிந்துரை',
    whyThisShelter: 'ஏன்?',
    simulateNeedChange: 'தேவை மாற்றம் (டெமோ)',
    setNeedZero: 'தேவை → 0',
    raiseUrgency: 'அவசரம் ↑',
    dropTemp3C: 'வெப்பம் → 3°C',
    underTheHood: 'தொழில்நுட்ப விவரம்',
    noActiveDeliveries: 'தற்போது உங்களிடம் செயலில் உள்ள விநியோகங்கள் இல்லை.',
    noBundlesMatch: 'தேர்ந்தெடுத்த வடிகட்டிக்கு பொருந்தவில்லை.',
    apiDown: 'Blanket Run API இணைக்க முடியவில்லை.',
    retry: 'மீண்டும் முயல்க',
    fireDoubleClaim: 'இரட்டைக் கோரிக்கை',
    raceStorm: 'ரேஸ் ஸ்டார்ம் (20)',
    runFullDemo: 'முழு டெமோ இயக்கு',
    warmthNights: 'வெப்ப இரவுகள்',
    downloadPng: 'தாக்க அட்டை (PNG)',
    shortTtlReset: 'மீட்டமை (90s TTL)',
    modeAws: 'AWS நேரடி',
    modeLocal: 'உள்ளூர் ஸ்டோர்',
  },
};

export const LANG_LABELS: Record<LangCode, string> = {
  en: 'EN',
  hi: 'हिं',
  ta: 'தமிழ்',
};
