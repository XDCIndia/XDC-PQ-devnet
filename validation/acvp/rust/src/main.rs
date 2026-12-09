//! acvp-fips204: NIST ACVP ML-DSA-44 vectors through the `fips204` crate at the
//! exact version xOneRS uses for XDPoS PQ votes (=0.5.0). One JSON line out.
use fips204::ml_dsa_44;
use fips204::traits::{KeyGen, SerDes, Signer, Verifier};
use serde_json::Value;
use std::collections::BTreeMap;

fn h(v: &Value) -> Vec<u8> { hex::decode(v.as_str().unwrap_or("")).unwrap() }
fn arr<const N: usize>(b: &[u8]) -> Option<[u8; N]> { b.try_into().ok() }

fn main() {
    let dir = std::env::args().nth(1).expect("vector dir");
    let load = |n: &str| -> Value {
        serde_json::from_str(&std::fs::read_to_string(format!("{dir}/{n}.json")).unwrap()).unwrap()
    };
    let mut res: BTreeMap<String, [u32; 3]> = BTreeMap::new(); // pass, fail, n/a
    let mut fails: Vec<String> = vec![];
    let mut mark = |k: &str, ok: bool, id: String, res: &mut BTreeMap<String, [u32; 3]>| {
        let e = res.entry(k.into()).or_insert([0; 3]);
        if ok { e[0] += 1 } else { e[1] += 1; fails.push(format!("{k}#{id}")) }
    };
    let na = |k: &str, res: &mut BTreeMap<String, [u32; 3]>| res.entry(k.into()).or_insert([0; 3])[2] += 1;

    for g in load("ML-DSA-keyGen-FIPS204")["testGroups"].as_array().unwrap() {
        if g["parameterSet"] != "ML-DSA-44" { continue; }
        for c in g["tests"].as_array().unwrap() {
            let seed: [u8; 32] = arr(&h(&c["seed"])).unwrap();
            let (pk, sk) = ml_dsa_44::KG::keygen_from_seed(&seed);
            let ok = pk.into_bytes().to_vec() == h(&c["pk"]) && sk.into_bytes().to_vec() == h(&c["sk"]);
            mark("keyGen", ok, c["tcId"].to_string(), &mut res);
        }
    }
    for g in load("ML-DSA-sigGen-FIPS204")["testGroups"].as_array().unwrap() {
        if g["parameterSet"] != "ML-DSA-44" { continue; }
        let pure = g["signatureInterface"] == "external" && g["preHash"] == "pure" && g["externalMu"] == false;
        let det = g["deterministic"] == true;
        for c in g["tests"].as_array().unwrap() {
            let id = format!("{}/{}", g["tgId"], c["tcId"]);
            if !pure { na("sigGen other interfaces", &mut res); continue; }
            let (msg, ctx, want) = (h(&c["message"]), h(&c["context"]), h(&c["signature"]));
            let pk = ml_dsa_44::PublicKey::try_from_bytes(arr(&h(&c["pk"])).unwrap()).unwrap();
            let sig: [u8; ml_dsa_44::SIG_LEN] = arr(&want).unwrap();
            mark("sigGen output verifies", pk.verify(&msg, &sig, &ctx), id.clone(), &mut res);
            let sk = ml_dsa_44::PrivateKey::try_from_bytes(arr(&h(&c["sk"])).unwrap()).unwrap();
            // deterministic = rnd of 32 zero bytes (FIPS 204 Alg. 2); hedged cases give rnd
            let rnd: [u8; 32] = if det { [0u8; 32] } else { arr(&h(&c["rnd"])).unwrap() };
            let got = sk.try_sign_with_seed(&rnd, &msg, &ctx).map(|s| s.to_vec() == want).unwrap_or(false);
            mark(if det { "sigGen deterministic exact" } else { "sigGen hedged exact (given rnd)" }, got, id, &mut res);
        }
    }
    for g in load("ML-DSA-sigVer-FIPS204")["testGroups"].as_array().unwrap() {
        if g["parameterSet"] != "ML-DSA-44" { continue; }
        let pure = g["signatureInterface"] == "external" && g["preHash"] == "pure" && g["externalMu"] == false;
        for c in g["tests"].as_array().unwrap() {
            let id = format!("{}/{}", g["tgId"], c["tcId"]);
            if !pure { na("sigVer other interfaces", &mut res); continue; }
            let expect = c["testPassed"] == true;
            let got = match (arr::<{ ml_dsa_44::PK_LEN }>(&h(&c["pk"])), arr::<{ ml_dsa_44::SIG_LEN }>(&h(&c["signature"]))) {
                (Some(pkb), Some(sig)) => match ml_dsa_44::PublicKey::try_from_bytes(pkb) {
                    Ok(pk) => pk.verify(&h(&c["message"]), &sig, &h(&c["context"])),
                    Err(_) => false,
                },
                _ => false,
            };
            mark("sigVer", got == expect, id, &mut res);
        }
    }
    let results: BTreeMap<_, _> = res.iter().map(|(k, v)| (k.clone(), serde_json::json!({"Pass": v[0], "Fail": v[1], "NA": v[2]}))).collect();
    println!("{}", serde_json::json!({"library": "fips204 0.5.0 (xOneRS)", "results": results, "failures": fails}));
}
