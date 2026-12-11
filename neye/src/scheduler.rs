//! Concurrency and rate control for probes.

use std::future::Future;
use std::sync::Arc;
use std::time::{Duration, Instant};

use tokio::sync::{Mutex, Semaphore};
use tokio::task::JoinSet;

#[derive(Debug, Clone)]
pub struct ScanConfig {
    pub concurrency: usize,
    pub rate: Option<u32>,
    pub timeout: Duration,
    pub retries: u32,
}

impl Default for ScanConfig {
    fn default() -> Self {
        Self {
            concurrency: 256,
            rate: None,
            timeout: Duration::from_millis(1500),
            retries: 1,
        }
    }
}

impl ScanConfig {
    pub fn limiter(&self) -> Option<Arc<RateLimiter>> {
        self.rate.map(|r| Arc::new(RateLimiter::new(r)))
    }
}

struct RateState {
    tokens: f64,
    last: Instant,
}

/// Simple token bucket, shared by every probe in a scan.
pub struct RateLimiter {
    rate: f64,
    state: Mutex<RateState>,
}

impl RateLimiter {
    pub fn new(rate: u32) -> Self {
        Self {
            rate: rate.max(1) as f64,
            state: Mutex::new(RateState {
                tokens: 1.0,
                last: Instant::now(),
            }),
        }
    }

    pub async fn acquire(&self) {
        loop {
            let wait = {
                let mut st = self.state.lock().await;
                let now = Instant::now();
                let elapsed = now.duration_since(st.last).as_secs_f64();
                st.tokens = (st.tokens + elapsed * self.rate).min(self.rate);
                st.last = now;
                if st.tokens >= 1.0 {
                    st.tokens -= 1.0;
                    return;
                }
                Duration::from_secs_f64((1.0 - st.tokens) / self.rate)
            };
            tokio::time::sleep(wait).await;
        }
    }
}

/// Run `f` over every item with at most `concurrency` probes in flight.
pub async fn run_pool<I, T, F, Fut, R>(items: I, concurrency: usize, f: F) -> Vec<R>
where
    I: IntoIterator<Item = T>,
    T: Send + 'static,
    F: Fn(T) -> Fut + Send + Sync + 'static,
    Fut: Future<Output = R> + Send,
    R: Send + 'static,
{
    let sem = Arc::new(Semaphore::new(concurrency.max(1)));
    let f = Arc::new(f);
    let mut set = JoinSet::new();

    for item in items {
        let permit = sem
            .clone()
            .acquire_owned()
            .await
            .expect("semaphore never closed");
        let f = f.clone();
        set.spawn(async move {
            let _permit = permit;
            f(item).await
        });
    }

    let mut out = Vec::new();
    while let Some(joined) = set.join_next().await {
        match joined {
            Ok(value) => out.push(value),
            Err(err) => tracing::warn!("probe task failed: {err}"),
        }
    }
    out
}
