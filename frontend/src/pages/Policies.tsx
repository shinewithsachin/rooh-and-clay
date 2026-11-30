import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { WhatsAppIcon } from '../components/Care';
import { formatWhatsapp, reportWindow, supportEmail, useStore, whatsappLink } from '../store';
import type { StoreInfo } from '../types';

/** Change these when the policy text changes. */
const PRIVACY_UPDATED = '4 October 2026';
const REFUNDS_UPDATED = '4 October 2026';

function PolicyPage({ eyebrow, title, updated, intro, sections }: {
  eyebrow: string;
  title: string;
  updated: string;
  intro: ReactNode;
  sections: { id: string; title: string; body: ReactNode }[];
}) {
  useEffect(() => {
    document.title = `${title} · Rooh & Clay`;
    return () => {
      document.title = 'Rooh & Clay';
    };
  }, [title]);

  return (
    <div className="container page policy">
      <header className="policy__head">
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p className="hint">Last updated {updated}</p>
        <div className="lede">{intro}</div>
      </header>
      <div className="policy__grid">
        <nav className="policy__toc" aria-label="On this page">
          <p className="eyebrow">On this page</p>
          <ol>
            {sections.map((s) => <li key={s.id}><a href={`#${s.id}`}>{s.title}</a></li>)}
          </ol>
        </nav>
        <div className="policy__body">
          {sections.map((s, i) => (
            <section key={s.id} id={s.id}>
              <h2><span>{String(i + 1).padStart(2, '0')}</span>{s.title}</h2>
              {s.body}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}

function ContactLines({ store }: { store: StoreInfo | undefined }) {
  const email = supportEmail(store);
  return (
    <ul className="policy__contact">
      {store?.whatsapp && (
        <li>WhatsApp: <a href={whatsappLink(store.whatsapp, 'Hi Rooh & Clay, ')} target="_blank" rel="noopener noreferrer">{formatWhatsapp(store.whatsapp)}</a></li>
      )}
      <li>Email: <a href={`mailto:${email}`}>{email}</a></li>
      {store?.phone && <li>Phone: <a href={`tel:${store.phone.replace(/[^\d+]/g, '')}`}>{store.phone}</a></li>}
      {store?.address && <li>Address: {store.address}</li>}
    </ul>
  );
}

function GrievanceOfficer({ store }: { store: StoreInfo | undefined }) {
  return (
    <>
      <p>
        If you have a complaint about an order, a refund or how we handle your personal data, please contact our
        Grievance Officer{store?.grievanceOfficer ? <>, <strong>{store.grievanceOfficer}</strong></> : ''}:
      </p>
      <ContactLines store={store} />
      <p>
        We acknowledge every complaint within 48 hours and resolve it within one month of receiving it, as the Consumer
        Protection (E-Commerce) Rules, 2020 require. Please include your order number if you have one.
      </p>
    </>
  );
}

export function PrivacyPolicy() {
  const store = useStore();
  const name = store?.legalName || 'Rooh & Clay';

  return (
    <PolicyPage
      eyebrow="Your data, your choice"
      title="Privacy policy"
      updated={PRIVACY_UPDATED}
      intro={
        <p>
          This policy explains what personal data {name} (&ldquo;Rooh &amp; Clay&rdquo;, &ldquo;we&rdquo;) collects when
          you use this website, why we need it, who we share it with and the rights you have. We collect only what we
          need to make and deliver your order, and we never sell your data. It is written to meet India&rsquo;s Digital
          Personal Data Protection Act, 2023 and the Information Technology Act, 2000 and its rules.
        </p>
      }
      sections={[
        {
          id: 'what',
          title: 'What we collect',
          body: (
            <ul>
              <li><strong>Your account:</strong> your name, email address and password. We store the password only as a secure one-way code (a hash), so nobody at Rooh &amp; Clay can read it.</li>
              <li><strong>Your orders:</strong> the delivery name, mobile number, address and PIN code you enter, what you ordered, any personalisation (such as the words on a candle label), order notes and your invoice.</li>
              <li><strong>Payments:</strong> how you chose to pay. If you pay online, our payment partner handles your card, UPI or bank details; we never see or store them.</li>
              <li><strong>Reviews:</strong> the rating, words and photos you post. Reviews are public and show your first name and the initial of your surname. We remove location and camera details from every photo.</li>
              <li><strong>Messages:</strong> what you send us by email or WhatsApp, including unboxing videos and photos for a refund or replacement.</li>
              <li><strong>Technical data:</strong> your IP address and basic records of requests to our server, which we use to keep the site secure (for example, to stop repeated sign-in attempts) and to fix problems.</li>
            </ul>
          ),
        },
        {
          id: 'cookies',
          title: 'Cookies and storage',
          body: (
            <>
              <p>
                We use two essential cookies to keep you signed in: one that lasts 15 minutes and one that lasts up to 7
                days. They can&rsquo;t be read by scripts on the page and aren&rsquo;t used for tracking. Your bag and a
                note that you are signed in are saved in your browser&rsquo;s storage, on your device only.
              </p>
              <p>
                We don&rsquo;t use advertising or analytics cookies. Our fonts load from Google Fonts, so your browser
                connects to Google&rsquo;s servers, which see your IP address.
              </p>
            </>
          ),
        },
        {
          id: 'why',
          title: 'Why we use it',
          body: (
            <ul>
              <li>To make, pack and deliver your order, and to keep you updated about it.</li>
              <li>To issue invoices and keep the tax and accounting records Indian law requires.</li>
              <li>To run your account and show your order history.</li>
              <li>To help you with questions, cancellations, refunds and replacements.</li>
              <li>To publish the reviews you choose to post.</li>
              <li>To protect the shop and our customers from fraud and misuse.</li>
            </ul>
          ),
        },
        {
          id: 'consent',
          title: 'Your consent',
          body: (
            <p>
              When you create an account, place an order, post a review or message us, you agree to us using your data
              for the purposes above. You can withdraw your consent at any time (see <a href="#rights">Your rights</a>);
              this stops future use, but doesn&rsquo;t undo what was done before, and we may then be unable to complete
              an open order. We will only send you marketing messages if you have agreed to receive them.
            </p>
          ),
        },
        {
          id: 'sharing',
          title: 'Who we share it with',
          body: (
            <>
              <ul>
                <li><strong>Delivery partners</strong> (India Post and courier companies) receive the name, address, PIN code and mobile number on your parcel.</li>
                <li><strong>Our payment partner</strong>, when you pay online, receives what it needs to process the payment.</li>
                <li><strong>Service providers</strong> that run the shop for us, such as cloud hosting and email delivery, process data only on our instructions.</li>
                <li><strong>Government authorities</strong>, only when the law requires it.</li>
              </ul>
              <p>We never sell or rent your personal data, and we don&rsquo;t share it for advertising.</p>
            </>
          ),
        },
        {
          id: 'retention',
          title: 'How long we keep it',
          body: (
            <ul>
              <li><strong>Account details:</strong> until you ask us to delete your account.</li>
              <li><strong>Orders and invoices:</strong> as long as tax and accounting laws require (currently up to 8 years), even if your account is deleted.</li>
              <li><strong>Sign-in sessions:</strong> deleted automatically once they expire.</li>
              <li><strong>Review photos:</strong> photos you remove, or upload but never post, are deleted automatically within two days.</li>
              <li><strong>Unboxing videos and claim photos:</strong> kept only until your request is settled, unless we need them for a dispute.</li>
            </ul>
          ),
        },
        {
          id: 'security',
          title: 'How we protect it',
          body: (
            <p>
              The site uses encrypted connections (HTTPS). Passwords are hashed, sign-in cookies are protected from
              scripts, and only the shop&rsquo;s owners can see orders. No system is perfectly secure; if a breach ever
              affects your data, we will inform you and the Data Protection Board of India as the law requires.
            </p>
          ),
        },
        {
          id: 'rights',
          title: 'Your rights',
          body: (
            <>
              <p>Under the Digital Personal Data Protection Act, 2023 you can ask us to:</p>
              <ul>
                <li>give you a summary of the personal data we hold about you and who we have shared it with;</li>
                <li>correct, complete or update your data;</li>
                <li>delete your data, apart from what the law requires us to keep, such as invoices;</li>
                <li>withdraw your consent;</li>
                <li>let someone you nominate exercise these rights if you die or can&rsquo;t act for yourself.</li>
              </ul>
              <p>
                Write to us using the details in <a href="#grievance">Contact and complaints</a>. We may ask you to
                confirm your identity, and we respond within the time the law allows. If you aren&rsquo;t satisfied with
                our answer, you can complain to the Data Protection Board of India.
              </p>
            </>
          ),
        },
        {
          id: 'children',
          title: 'Children',
          body: (
            <p>
              Our shop is meant for adults. If you are under 18, please ask a parent or guardian to place the order for
              you. If we learn that we have collected a child&rsquo;s data without a parent&rsquo;s consent, we will
              delete it.
            </p>
          ),
        },
        {
          id: 'changes',
          title: 'Changes to this policy',
          body: (
            <p>
              If we change how we use your data, we will update this page and the date at the top. For important
              changes we will also tell signed-in customers before they take effect.
            </p>
          ),
        },
        { id: 'grievance', title: 'Contact and complaints', body: <GrievanceOfficer store={store} /> },
      ]}
    />
  );
}

export function RefundPolicy() {
  const store = useStore();
  const days = store?.reportWithinDays ?? 2;
  const deadline = reportWindow(days);
  const whatsapp = store?.whatsapp;

  return (
    <PolicyPage
      eyebrow="If something isn't right"
      title="Returns, refunds and cancellations"
      updated={REFUNDS_UPDATED}
      intro={
        <>
          <p>
            Every piece is made and packed by hand. If your order arrives damaged, defective or not what you expected,
            tell us and we will put it right.
          </p>
          <div className="care-note care-note--policy">
            <p>
              <strong>Please record a video while you open your parcel.</strong> Start with the sealed parcel and its
              shipping label, then open it and show each piece, in one continuous video. To ask for a refund or a
              replacement, send this unboxing video to us on WhatsApp within {deadline} of delivery.
            </p>
            {whatsapp ? (
              <a className="btn btn--whatsapp btn--small" href={whatsappLink(whatsapp, 'Hi Rooh & Clay, I need help with my order RC-')} target="_blank" rel="noopener noreferrer">
                <WhatsAppIcon /> WhatsApp {formatWhatsapp(whatsapp)}
              </a>
            ) : (
              <a className="btn btn--ghost btn--small" href={`mailto:${supportEmail(store)}`}>Email {supportEmail(store)}</a>
            )}
          </div>
        </>
      }
      sections={[
        {
          id: 'cancel',
          title: 'Cancelling an order',
          body: (
            <>
              <p>
                You can cancel your order yourself from <Link to="/account">your account</Link> while it shows
                &ldquo;Order placed&rdquo;. Once it is confirmed, message us on WhatsApp: if it hasn&rsquo;t been
                shipped yet, we will cancel it.
              </p>
              <p>
                Personalised candles are poured to your order, so once pouring has started we may not be able to cancel
                them.
              </p>
            </>
          ),
        },
        {
          id: 'damaged',
          title: 'Damaged, defective or wrong items',
          body: (
            <>
              <p>Send us on WhatsApp, within {deadline} of delivery:</p>
              <ol>
                <li>your order number (it starts with RC-);</li>
                <li>your unboxing video;</li>
                <li>clear photos of the damage or the problem.</li>
              </ol>
              <p>
                Once we have checked them, you choose a free replacement or a full refund, including what you paid for
                shipping. You don&rsquo;t pay to send anything back, and for broken pieces we usually won&rsquo;t need
                them returned.
              </p>
            </>
          ),
        },
        {
          id: 'not-happy',
          title: 'Not happy with your piece',
          body: (
            <>
              <p>
                If a piece isn&rsquo;t what you expected, tell us on WhatsApp within {deadline} of delivery and send your
                unboxing video. You can return it if it is unused and in its original packaging. We refund the price of
                the piece as soon as it reaches us in the same condition. Please pack it as carefully as we did; the
                cost of sending it back is yours.
              </p>
              <p>For hygiene and personalisation reasons, these can only be returned if they are damaged, defective or wrong:</p>
              <ul>
                <li>personalised candles (with your choice of label, fragrance or colour);</li>
                <li>candles that have been lit;</li>
                <li>clay cookware that has been used or seasoned.</li>
              </ul>
            </>
          ),
        },
        {
          id: 'handmade',
          title: 'Handmade, not identical',
          body: (
            <p>
              Each piece is made by hand, so small differences are part of its character, not defects: speckles and
              tiny air pockets in Jesmonite, slight changes in the colour, size and finish of clay, and the soft frosting
              natural to soy wax. Our product photos show these variations.
            </p>
          ),
        },
        {
          id: 'refunds',
          title: 'How refunds are paid',
          body: (
            <>
              <ul>
                <li>We review your video and photos and reply within 2 working days.</li>
                <li>Approved refunds are paid within 5 to 7 working days.</li>
                <li>Online payments are refunded to the same card, UPI or bank account. For cash on delivery orders, we pay the refund to the UPI ID or bank account you give us.</li>
              </ul>
              <p className="notice">
                We will never ask for your UPI PIN, an OTP or your card details to send a refund. Anyone who does is not
                Rooh &amp; Clay.
              </p>
            </>
          ),
        },
        {
          id: 'missing',
          title: 'Late or missing parcels',
          body: (
            <p>
              If your parcel hasn&rsquo;t arrived when expected, message us with your order number and we will chase it
              with the courier. If it is lost in transit, we send a replacement or refund you in full.
            </p>
          ),
        },
        {
          id: 'contact',
          title: 'Contact and complaints',
          body: (
            <>
              <GrievanceOfficer store={store} />
              <p className="hint">
                This policy doesn&rsquo;t affect your rights under the Consumer Protection Act, 2019. How we handle the
                videos and photos you send is explained in our <Link to="/privacy-policy">privacy policy</Link>.
              </p>
            </>
          ),
        },
      ]}
    />
  );
}
