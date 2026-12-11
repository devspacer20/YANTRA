//! Live terminal dashboard (ratatui/crossterm).

use std::collections::BTreeSet;
use std::net::IpAddr;
use std::time::{Duration, Instant};

use anyhow::Result;
use crossterm::event::{self, Event, KeyCode, KeyEventKind};
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Modifier, Style};
use ratatui::widgets::{Block, Borders, Cell, Gauge, Paragraph, Row, Table};
use ratatui::{DefaultTerminal, Frame};
use tokio::sync::mpsc;

use crate::scan::{PortResult, PortState};

pub struct TuiMeta {
    pub targets: usize,
    pub ports: usize,
}

struct App {
    entries: Vec<PortResult>,
    scanned: u64,
    total: u64,
    open: u64,
    hosts_total: usize,
    hosts_up: BTreeSet<IpAddr>,
    started: Instant,
    done: bool,
    scroll: usize,
}

impl App {
    fn new(meta: TuiMeta) -> Self {
        Self {
            entries: Vec::new(),
            scanned: 0,
            total: (meta.targets as u64) * (meta.ports as u64),
            open: 0,
            hosts_total: meta.targets,
            hosts_up: BTreeSet::new(),
            started: Instant::now(),
            done: false,
            scroll: 0,
        }
    }

    fn push(&mut self, result: PortResult) {
        self.scanned += 1;
        if result.state == PortState::Open {
            self.open += 1;
            self.hosts_up.insert(result.ip);
            self.entries.push(result);
            self.entries.sort_by_key(|r| (r.ip, r.port));
        }
    }

    fn scroll_down(&mut self) {
        self.scroll = (self.scroll + 1).min(self.entries.len().saturating_sub(1));
    }

    fn scroll_up(&mut self) {
        self.scroll = self.scroll.saturating_sub(1);
    }

    fn scroll_page(&mut self, amount: usize, down: bool) {
        if down {
            self.scroll = (self.scroll + amount).min(self.entries.len().saturating_sub(1));
        } else {
            self.scroll = self.scroll.saturating_sub(amount);
        }
    }

    fn draw(&self, frame: &mut Frame<'_>) {
        let chunks = Layout::default()
            .direction(Direction::Vertical)
            .constraints([
                Constraint::Length(3),
                Constraint::Length(3),
                Constraint::Min(5),
                Constraint::Length(1),
            ])
            .split(frame.area());

        let status = if self.done { "complete" } else { "scanning" };
        let header = Paragraph::new(format!(
            " neye {} · {} host(s) · {} open port(s) · {:.1}s · {status}",
            env!("CARGO_PKG_VERSION"),
            self.hosts_total,
            self.open,
            self.started.elapsed().as_secs_f64()
        ))
        .style(
            Style::default()
                .fg(Color::Cyan)
                .add_modifier(Modifier::BOLD),
        )
        .block(
            Block::default()
                .borders(Borders::ALL)
                .border_style(Style::default().fg(Color::Cyan))
                .title(" neye "),
        );
        frame.render_widget(header, chunks[0]);

        let ratio = if self.total == 0 {
            0.0
        } else {
            self.scanned as f64 / self.total as f64
        };
        let gauge = Gauge::default()
            .block(Block::default().borders(Borders::ALL).title(format!(
                " {status} · {} hosts with open ports ",
                self.hosts_up.len()
            )))
            .gauge_style(
                Style::default()
                    .fg(if self.done {
                        Color::Green
                    } else {
                        Color::Yellow
                    })
                    .bg(Color::Black),
            )
            .ratio(ratio.clamp(0.0, 1.0))
            .label(format!("{}/{} probes", self.scanned, self.total));
        frame.render_widget(gauge, chunks[1]);

        let header_row = Row::new(vec!["HOST", "PORT", "SERVICE", "PRODUCT", "VERSION"]).style(
            Style::default()
                .fg(Color::Black)
                .bg(Color::Cyan)
                .add_modifier(Modifier::BOLD),
        );
        let visible = chunks[2].height.saturating_sub(3) as usize;
        let rows: Vec<Row> = self
            .entries
            .iter()
            .skip(self.scroll)
            .take(visible)
            .map(|r| {
                let service = r.service.as_ref();
                Row::new(vec![
                    Cell::from(r.ip.to_string()),
                    Cell::from(r.port.to_string()),
                    Cell::from(service.map(|s| s.name.clone()).unwrap_or_default()),
                    Cell::from(service.and_then(|s| s.product.clone()).unwrap_or_default()),
                    Cell::from(service.and_then(|s| s.version.clone()).unwrap_or_default()),
                ])
            })
            .collect();
        let widths = [
            Constraint::Length(24),
            Constraint::Length(6),
            Constraint::Length(13),
            Constraint::Length(20),
            Constraint::Min(8),
        ];
        let table = Table::new(rows, widths)
            .header(header_row)
            .column_spacing(1)
            .block(
                Block::default()
                    .borders(Borders::ALL)
                    .title(format!(" open ports ({}) ", self.open)),
            );
        frame.render_widget(table, chunks[2]);

        let footer = Paragraph::new(" q quit   ↑/↓ scroll   pgup/pgdn page   g/G top/bottom")
            .style(Style::default().fg(Color::DarkGray));
        frame.render_widget(footer, chunks[3]);
    }
}

pub async fn run(mut rx: mpsc::Receiver<PortResult>, meta: TuiMeta) -> Result<()> {
    let mut terminal = ratatui::init();
    let mut app = App::new(meta);
    let result = event_loop(&mut terminal, &mut app, &mut rx).await;
    ratatui::restore();
    result
}

async fn event_loop(
    terminal: &mut DefaultTerminal,
    app: &mut App,
    rx: &mut mpsc::Receiver<PortResult>,
) -> Result<()> {
    loop {
        loop {
            match rx.try_recv() {
                Ok(result) => app.push(result),
                Err(mpsc::error::TryRecvError::Empty) => break,
                Err(mpsc::error::TryRecvError::Disconnected) => {
                    app.done = true;
                    break;
                }
            }
        }

        terminal.draw(|frame| app.draw(frame))?;

        if event::poll(Duration::from_millis(50))?
            && let Event::Key(key) = event::read()?
            && key.kind == KeyEventKind::Press
        {
            match key.code {
                KeyCode::Char('q') | KeyCode::Esc => return Ok(()),
                KeyCode::Down | KeyCode::Char('j') => app.scroll_down(),
                KeyCode::Up | KeyCode::Char('k') => app.scroll_up(),
                KeyCode::PageDown => app.scroll_page(10, true),
                KeyCode::PageUp => app.scroll_page(10, false),
                KeyCode::Char('g') => app.scroll = 0,
                KeyCode::Char('G') => {
                    app.scroll = app.entries.len().saturating_sub(1);
                }
                _ => {}
            }
        }

        tokio::time::sleep(Duration::from_millis(30)).await;
    }
}
