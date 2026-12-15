# App Store Connect draft · 2026-12-13

Peachline is a working name. Confirm availability in App Store Connect and check trademarks before committing to branding. There is no reservation. Confirm the publisher, copyright year, licensed territories, seller status, support and privacy URLs, reviewer contact, tax and banking agreements, age rating questionnaire, export classification and applicable consumer disclosures. Suggested category Travel. iPhone with iOS 26+. No tracking, ads or location permission. No release territory is cleared yet.

| Language | Subtitle | Keywords |
| --- | --- | --- |
| English | Train Cancellation Alerts | train,rail,commute,cancelled,departure,alarm,notification |
| Deutsch | Meldungen bei Zugausfall | Bahn,Pendler,Zugausfall,Abfahrt,Wecker,Benachrichtigung |
| Français | Alertes de trains supprimés | train,trajet,suppression,départ,réveil,notification |
| Italiano | Avvisi per treni cancellati | treno,pendolare,cancellazione,partenza,sveglia,avviso |

## English

Choose a direct train and a time to check it. See coverage before saving. Check once or on the weekdays you choose. By default, you get a notification only when the check confirms a cancellation affecting your journey. Later changes are not monitored.

An optional later alarm requires a personal Shortcuts automation, permission and a connection. Delivery and wake-up cannot be guaranteed. Coverage depends on the route and date. One successful check is free per account. Continue with Peachline Plus, a monthly auto-renewable subscription. Cancel in Apple subscriptions before renewal.

## Deutsch

Wähle einen direkten Zug und die Prüfzeit. Prüfe vor dem Speichern die Abdeckung. Einmalig oder an ausgewählten Wochentagen. Standardmäßig erhältst du nur bei einem bestätigten Ausfall auf deiner Strecke eine Mitteilung. Spätere Änderungen werden nicht erfasst.

Ein späterer Wecker benötigt eine persönliche Automation in Kurzbefehle, eine Freigabe und eine Verbindung. Keine Garantie für Zustellung oder Wecken. Die Abdeckung hängt von Strecke und Datum ab. Eine erfolgreiche Prüfung pro Konto ist gratis. Peachline Plus verlängert sich monatlich automatisch. Vor der Verlängerung bei Apple kündigen.

## Français

Choisissez un train direct et l’heure de vérification. Vérifiez la couverture avant d’enregistrer. Une fois ou les jours de votre choix. Par défaut, seule une suppression confirmée affectant votre trajet déclenche une notification. Les changements ultérieurs ne sont pas suivis.

Un réveil facultatif nécessite une automatisation personnelle dans Raccourcis, une autorisation et une connexion. Réception et réveil sans garantie. La couverture dépend du trajet et de la date. Une vérification concluante offerte par compte. Peachline Plus se renouvelle automatiquement chaque mois. Résiliez dans les abonnements Apple avant le renouvellement.

## Italiano

Scegli un treno diretto e l’ora del controllo. Verifica la copertura prima di salvare. Una volta o nei giorni scelti. Di norma ricevi una notifica solo se il controllo conferma una cancellazione che riguarda il viaggio. Le variazioni successive non vengono monitorate.

La sveglia facoltativa richiede un’automazione personale in Comandi Rapidi, un’autorizzazione e una connessione. Consegna e risveglio non sono garantiti. Copertura per tratta e data. Un controllo riuscito gratuito per account. Peachline Plus si rinnova automaticamente ogni mese. Annulla negli abbonamenti Apple prima del rinnovo.

## Peachline Plus

One monthly subscription in a single group. Disable Family Sharing and introductory offers. The free check is an account benefit, with no trial conversion. Use product ID `com.railnudge.plus.monthly` only after confirming the bundle and namespace.

| Locale | Subscription description |
| --- | --- |
| en | Continue one-off and repeating train checks. |
| de | Weitere einzelne und wiederkehrende Zugprüfungen. |
| fr | Continuez les vérifications uniques ou répétées. |
| it | Continua i controlli singoli e ripetuti. |

Request EUR 2.00 in Germany, France and Italy and CHF 2.00 in Switzerland. Availability remains unverified. Run Scripts/prices with an authorized read-only App Store Connect token file and the subscription resource ID. It queries each territory, prints exact or nearest returned choices and writes nothing. Obtain owner approval for every substitution before configuring prices. The .storekit price is a local example. Runtime checkout uses StoreKit displayPrice and checks the subscription period.

See [subscription pricing](https://developer.apple.com/help/app-store-connect/manage-subscriptions/manage-pricing-for-auto-renewable-subscriptions/) and [subscription price points](https://developer.apple.com/documentation/appstoreconnectapi/get-v1-subscriptions-_id_-pricepoints).
