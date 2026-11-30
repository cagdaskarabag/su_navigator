# External sign-in (LDAP and SAML): verification checklist (0.17.0, D-094)

SUNavigator reads the roles of a scheduled-search owner from Splunk's user record. When the owner signs in through LDAP
or SAML, those roles come from a group mapping, and the readiness findings say so (D-094). This page is a checklist: what
was verified, what was only written down as a runbook, and what is still open.

Status markers used below:

- **[V]** Verified result. Standalone Splunk Enterprise 10.6.2.5, 30 Nov 2026, one throwaway instance. Not a search head
  cluster (D-089).
- **[R]** Runbook step. The steps were followed on 30 Nov 2026, but no result is recorded for them separately, and they
  have not been re-run since. The throwaway instance and the identity providers used on 30 Nov 2026 were removed
  afterwards, so these steps cannot be repeated from this repository as it stands. Re-run them before relying on them.

Placeholders: `<ldap-host>`, `<base-dn>`, `<splunk-host>`, `<idp-host>`, `<realm>`, `<password-file>`. Never put a
password, token or cookie in this document or in a recorded read.

## 1. Verified results [V]

| Item | Result |
| --- | --- |
| Splunk Enterprise | 10.6.2.5, standalone, 30 Nov 2026. Not the validated search head cluster (D-089). |
| LDAP directory | OpenLDAP 2.6.10 with the `mdb` backend, three users, two `groupOfNames` groups. |
| LDAP sign-in | Each of the three users signs in through the Splunk LDAP strategy. `authentication/users` reports `type` `LDAP` for each. |
| LDAP role mapping | The admin-group user gets `admin`. The analyst-group users get `ucm_viewer` and `user`. |
| SAML identity provider | Keycloak 26.1.0 in development mode, a SAML 2.0 client for Splunk, the same two groups mapped to a `role` attribute. |
| SAML sign-in | The browser flow ran end to end for the same three users: Splunk posted an AuthnRequest, the identity provider accepted the password and posted a signed response to Splunk's assertion consumer service, and Splunk created each user. |
| SAML role mapping | The admin-group user gets `admin`; the analyst-group users get `ucm_viewer` and `user`. All report `type` `SAML`. |
| Recorded reads | Taken on 30 Nov 2026 as JSON (usernames, types, roles, names, emails; no passwords, tokens or cookies). Kept outside the repository and not reproduced here. |
| Product code | `readiness/principal.py` reads `type` and `roles`. For an LDAP or SAML owner the index-access finding says the grant belongs in the group mapping (D-094). Unit tests `test_auth_type_comes_from_the_user_record` and `test_external_roles_say_the_mapping_is_the_fix` cover the wording. The reader was not run against a live SAML owner. |

## 2. Not verified

- **Search head cluster.** The authentication settings were set on one standalone instance. Whether an LDAP strategy or
  an IdP certificate replicates to the other members was not tested. Splunk's notes on replicated IdP certificates
  (`replicateCertificates`) apply to a cluster.
- **Signed requests and encryption.** The SAML client accepted unsigned AuthnRequests (`signAuthnRequest = 0`). Signed
  requests, encrypted assertions, single logout, IdP-initiated sign-in and attribute queries were not exercised.
- **HTTPS.** Both Splunk Web and the identity provider ran over plain HTTP on a loopback address, so the identity
  provider's session cookies (marked `Secure`) had to be accepted for localhost. Production must use HTTPS. The
  certificate check in the SAML stanza (`sslVerifyServerCert`) was left at its default (false), and Splunk logs a
  warning for it on each SAML request.
- **Other identity providers.** Only Keycloak 26.1.0 was used. Active Directory, Entra ID, Okta and AD FS were not tested.
- **Splunk Cloud.** Out of scope (D-078).

## 3. LDAP runbook

Run these on a throwaway instance only. Keep every password in a file with mode 600 and turn shell tracing off while
you handle it.

1. [R] Install the directory server, with the `mdb` backend module loaded. Build the configuration with the module path
   and `moduleload` for `back_mdb`, or the server reports the backend as unknown.
2. [R] Load the base entries: the organisation (`<base-dn>`), an people organisational unit, a groups organisational unit,
   three `inetOrgPerson` users with `mail` set, and two `groupOfNames` groups whose `member` values are the users' DNs.
   Hash passwords with `slappasswd` and load only the hashes.
3. [V] Check the directory from the Splunk host before touching Splunk: an `ldapsearch` as the directory's bind user for
   one of the users returns its DN.
4. [V] Configure the Splunk LDAP strategy in `authentication.conf` (stanza `[<name>]`): `host`, `port`, `bindDN`,
   `bindDNpassword` (Splunk encrypts it on write), `userBaseDN`, `userNameAttribute = uid`, `userSearchFilter` for
   `inetOrgPerson`, `groupBaseDN`, `groupMemberAttribute = member`, `groupNameAttribute = cn`, `groupBaseFilter` for
   `groupOfNames`, `emailAttribute = mail`, `realNameAttribute = cn`. Set `[authentication] authType = LDAP` and
   `authSettings = <name>`.
5. [V] Map groups to roles in `[roleMap_<name>]`, one line per role, with the group names separated by semicolons.
6. [V] Restart Splunk. Read each user's sign-in context as that user (`services/authentication/current-context`) and
   expect the roles from step 5.
7. [V] As the local admin, read `services/authentication/users` and check that `type` is `LDAP` and `roles` matches.
8. [V] Record the reads (usernames, types, roles, no passwords) with the date and the Splunk version.

## 4. SAML checklist

- [ ] [V] Choose the Splunk service provider values before the identity provider is configured: the entity ID, the
  assertion consumer service URL (`<splunk-host>/saml/acs`), and the web port (`redirectPort`). The identity provider
  needs the entity ID as the client ID and the assertion consumer URL as a valid redirect URI.
- [ ] [V] Identity provider: a realm and a SAML client for Splunk. If Splunk does not sign its requests
  (`signAuthnRequest = 0`), turn off the client's requirement that requests are signed. Keycloak requires that by default
  and rejects an unsigned AuthnRequest with `invalid_signature`.
- [ ] [V] Attributes: a `role` attribute with one value per group the user is in (group membership mapper, full path
  off), plus `mail` and `realName`. Splunk reads them through `[authenticationResponseAttrMap_SAML]`.
- [ ] [V] Certificate: export the identity provider's signing certificate from its SAML descriptor to a PEM file and point
  `idpCertPath` at it.
- [ ] [V] Splunk `authentication.conf`, stanza `[<name>]`: `authType = SAML`, `fqdn`, `redirectPort`, `idpSSOUrl`,
  `idpCertPath`, `entityId`, `issuerId` (the identity provider's entity ID), `signAuthnRequest = 0`,
  `signedAssertion = 1`, `nameIdFormat`, and the signature algorithm and digest settings the identity provider uses.
- [ ] [V] Role map: the stanza must be named `[roleMap_SAML]`, not `[roleMap_<name>]` (section 5). Set
  `[authentication] authSettings = <name>` and `authType = SAML`.
- [ ] [V] Sign-in: open the Splunk login page, follow the identity provider's form and check that Splunk creates the user
  with `type` `SAML`. A first attempt can fail with an HTTP 400 from the identity provider or with a SAML status on
  Splunk's account status page. Read the identity provider's log and `splunkd.log` (`UiSAML`, `SAMLConfig`,
  `UserManager`) before changing anything else.
- [ ] [V] Read back: as the local admin, `services/authentication/users` shows each SAML user with `type` `SAML` and the
  mapped roles. As each user, `services/authentication/current-context` returns the same roles.
- [ ] [R] Clean up: restore the previous `authType` (or only the local admin), stop the identity provider and delete its
  data. Not recorded on 30 Nov 2026; check it on any future run.

## 5. Problems found on the way [V]

- Splunk looks up the SAML role map by the fixed name `roleMap_SAML`. The LDAP map is named after its authentication
  stanza; the SAML map is not. With another name, Splunk logs that it could not find `roleMap_SAML`, and every user gets
  no role.
- LDAP group mapping is in `authentication.conf` for this path. The `admin/LDAP-groups` REST endpoint takes a
  `<authSettings>,<group>` key and one role per entry, which is easy to get wrong.
- Only one `authType` is active at a time. The LDAP stanza was kept in the file while SAML was tested, and the LDAP reads
  were taken before the switch.

## 6. Open questions

- Which identity provider and which Splunk version run in production, and is SAML or LDAP the sign-in method for the
  scheduled-search owner? An externally signed-in `ucm_scheduler` account needs its role granted through the group
  mapping, and SUNavigator says so.
- Is a standalone check enough for this release, or must SAML be validated on a search head cluster with an HTTPS
  identity provider first? Section 2 lists what is missing.
