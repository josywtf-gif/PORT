# Public test identity only
The committed JKS is intentionally public for repeatable test builds; password android, alias portdebug. Anyone can sign a malicious APK with this key. Never use for production or exported games. The installer checks package and version as well as signature; authenticity still depends on trusted distribution. Keep a distinct private key for game exports.
