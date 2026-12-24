//! The real `Http`, on ureq.
use std::io::BufReader;
use std::sync::Arc;
use std::time::Duration;

use ureq::Agent;
use ureq::http::{Request, header};
use ureq::tls::TlsConfig;

use super::{Http, HttpRequest, HttpResponse};

pub struct UreqHttp {
    agent: Agent,
}

impl UreqHttp {
    #[allow(clippy::new_without_default)]
    pub fn new() -> UreqHttp {
        // deprecated for having no post-quantum keys; aws-lc would need cmake for Android
        #[allow(deprecated)]
        let ring = Arc::new(rustls::crypto::ring::default_provider());
        let tls = TlsConfig::builder()
            .unversioned_rustls_crypto_provider(ring)
            .build();
        let config = Agent::config_builder()
            .tls_config(tls)
            // 304, 404 and 429 are answers
            .http_status_as_error(false)
            .timeout_connect(Some(Duration::from_secs(15)))
            .timeout_recv_response(Some(Duration::from_secs(30)))
            .timeout_recv_body(Some(Duration::from_secs(300)))
            .build();
        UreqHttp {
            agent: config.into(),
        }
    }
}

impl Http for UreqHttp {
    fn send(&self, request: &HttpRequest) -> Result<HttpResponse, String> {
        let mut builder = match request.body {
            Some(_) => Request::post(&request.url),
            None => Request::get(&request.url),
        };
        for (name, value) in &request.headers {
            builder = builder.header(*name, value);
        }
        let response = match &request.body {
            Some(body) => builder
                .body(body.as_str())
                .map_err(|e| e.to_string())
                .and_then(|r| self.agent.run(r).map_err(|e| e.to_string()))?,
            None => builder
                .body(())
                .map_err(|e| e.to_string())
                .and_then(|r| self.agent.run(r).map_err(|e| e.to_string()))?,
        };
        let etag = response.headers().get(header::ETAG);
        Ok(HttpResponse {
            status: response.status().as_u16(),
            etag: etag.and_then(|v| v.to_str().ok()).map(str::to_string),
            body: Box::new(BufReader::new(response.into_body().into_reader())),
        })
    }
}
